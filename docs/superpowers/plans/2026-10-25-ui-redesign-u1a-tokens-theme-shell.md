# UI redesign U1a: Tokens, theme and shell Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the whole app the Paper Soft look (rounded controls and cards, same flat palette) with a working dark theme, a theme switch, the new nav rail with a run card, and the shared building blocks the other U1 parts use.

**Architecture:** The colours already live in CSS variables in `frontend/src/styles/tokens.css` and reach Tailwind through `@theme inline`, so dark mode is a second variable set under `:root[data-theme='dark']`, plus new tokens. Three guard tests keep both sets complete, readable (contrast) and honest (no solid-indigo fill, no `text-ochre`, no hard-coded hex in components). Four small shared pieces (`Card`, `Pill`, `ScrollRegion`, the theme code) and the run card are built here; the pages' own re-layouts belong to U1b to U1e.

**Tech Stack:** React 19, Vite, Tailwind 4 (`@theme inline`), react-router 8.5 (`BrowserRouter`), lucide-react, Vitest + Testing Library (jsdom), Playwright.

**Spec:** `docs/superpowers/specs/2026-10-25-ui-redesign-design.md` (sections 2.1, 2.2, 5, 6). The visual reference is `docs/superpowers/specs/2026-10-25-ui-redesign-mock.html` (its `:root` and `[data-theme="dark"]` blocks hold every colour value). Where the spec and the mock differ, the spec wins.

## Global Constraints

- IBM Plex Sans everywhere, sentence case, no all-caps, no shadows, no gradients, no emoji, no robot or sparkle icons. Monospace only in tag chips, the message window and history ids.
- Radii: controls 6px, cards 10px, message window 8px, status chips full pills; nothing above 12px.
- Every text and background pair is at least 4.5:1 in both themes.
- The theme is the `data-theme` attribute on `<html>`, set before the first paint; the first visit follows `prefers-color-scheme`; the choice is kept in `localStorage` under the key `gt-theme`, every read and write wrapped in try/catch; the app works with storage blocked. Light and Dark only, no "System" option.
- A solid indigo fill is `bg-indigo-solid` (never `bg-indigo`); text on a light surface that is ochre uses `text-ochre-ink` (never `text-ochre`); moss text on a moss tint uses `text-moss-ink`.
- No new dependency. Tests first. Commit messages `<type>: <description>`. Do not commit `tools/VNTextPatch/names.xml`.
- Run frontend commands from `frontend/`: `npm test`, `npm run lint`, `npm run build`, `npm run e2e`.

## Review Focus

1. A first paint in the wrong theme, or a crash when `localStorage` or `matchMedia` is missing (jsdom has no `matchMedia`): pinned in Task 3.
2. A solid-indigo fill or an ochre text colour left behind that turns unreadable in dark: pinned by the guard tests in Task 1.
3. The run card polling forever, after unmount, after a slug change, or showing a stale or error state: pinned in Task 4.
4. Existing `NavRail` and `ProjectShell` tests starting to hit the network through the new status hook: handled in Task 5 with a default stub.
5. The Projects page has no nav rail, so it would have no theme switch: handled in Task 6.

## File structure

- Modify `frontend/src/styles/tokens.css` (light and dark sets, new tokens, radii, `text-page`, `.scroll-thin`).
- Modify `frontend/index.html` (inline theme script).
- Create `frontend/src/theme.ts`, `frontend/src/theme.test.ts`, `frontend/src/indexHtml.test.ts`.
- Create `frontend/src/styles/tokens.test.ts`, `frontend/src/styles/contrast.test.ts`, `frontend/src/styles/guards.test.ts`.
- Create `frontend/src/components/common/Card.tsx`, `Pill.tsx`, `ScrollRegion.tsx` and their tests.
- Create `frontend/src/components/layout/ThemeSwitch.tsx`, `useRunStatus.ts`, `RunCard.tsx` and their tests.
- Modify `frontend/src/components/layout/NavRail.tsx`, `NavRail.test.tsx`, `ProjectShell.tsx`, `ProjectShell.test.tsx`.
- Modify `frontend/src/components/common/buttons.ts` and the other files that use a solid indigo fill or `text-ochre` (found by the Task 1 guard test).
- Modify `frontend/src/pages/PatchPage.tsx` and `ProjectsPage.tsx` (cards on the paper background, the switch on the Projects page) and their tests.
- Create `frontend/e2e/theme.spec.ts`.

---

### Task 1: Tokens, dark set, guards

**Files:**
- Modify: `frontend/src/styles/tokens.css`, `frontend/src/components/common/buttons.ts`, and every file the guard test names
- Create: `frontend/src/styles/tokens.test.ts`, `frontend/src/styles/contrast.test.ts`, `frontend/src/styles/guards.test.ts`

**Interfaces:**
- Produces: the colour utilities `bg-input`, `bg-indigo-solid`, `border-indigo-line`, `text-moss-ink`, `bg-moss-tint`, `text-ochre-ink`, `bg-ochre-tint`, `bg-crimson-tint`, `border-textbox-line`, `bg-del-strong`, `bg-add-strong`, `bg-why`, `bg-need-bg`, `border-need-line`, `bg-need-why`, `bg-bad-bg`, `border-bad-line`, `bg-bad-why`, `border-danger-line`, `text-step` (a muted separator colour); the radii `rounded-control` (6px), `rounded-card` (10px), `rounded-window` (8px); `text-page` at 22px/28px. `text-indigo` is now the text colour that is also readable on dark; a solid fill uses `bg-indigo-solid`.

The variable values (light / dark). The set is exactly these names in both blocks:

| Variable | Light | Dark |
|---|---|---|
| `--paper` | `#eef1f4` | `#11151c` |
| `--surface` | `#ffffff` | `#181e29` |
| `--input` | `#ffffff` | `#121821` |
| `--ink` | `#1d2433` | `#e7eaf0` |
| `--muted` | `#5e6878` | `#98a3b6` |
| `--rule` | `#d6dce4` | `#2a3344` |
| `--indigo` | `#2f4a86` | `#9db4ec` |
| `--indigo-solid` | `#2f4a86` | `#3f5ea6` |
| `--indigo-tint` | `#e6ebf5` | `#202b47` |
| `--indigo-line` | `#aab8d6` | `#3b4d79` |
| `--moss` | `#4f7a43` | `#8cc27a` |
| `--moss-ink` | `#47703c` | `#8cc27a` |
| `--moss-tint` | `#e8f0e4` | `#1e2d1d` |
| `--ochre` | `#b7862b` | `#d9a840` |
| `--ochre-ink` | `#85600f` | `#e2b65c` |
| `--ochre-tint` | `#f7efdc` | `#322910` |
| `--crimson` | `#b23a3a` | `#e57f7f` |
| `--crimson-tint` | `#f8e9e9` | `#3b2123` |
| `--danger-line` | `#e0b4b4` | `#5a3335` |
| `--why` | `#f6f8fc` | `#1b2336` |
| `--need-bg` | `#fdfaf2` | `#241f12` |
| `--need-line` | `#e4d3a8` | `#4a3d1c` |
| `--need-why` | `#fbf5e6` | `#2c2512` |
| `--bad-bg` | `#fdf6f6` | `#261a1c` |
| `--bad-line` | `#ecc7c7` | `#4d2e30` |
| `--bad-why` | `#fbefef` | `#311f21` |
| `--textbox` | `#1f2638` | `#0a0d14` |
| `--textbox-ink` | `#f2f4f8` | `#e9edf5` |
| `--textbox-line` | `transparent` | `#2a3344` |
| `--step` | `#b0b8c5` | `#4a5468` |
| `--del-strong` | `#f0c3c3` | `#6a2f33` |
| `--add-strong` | `#c6dfbd` | `#35552f` |

- [ ] **Step 1: Write the failing tests.** Read `tokens.css` with `readFileSync(new URL('./tokens.css', import.meta.url), 'utf8')` in all three.
  - `tokens.test.ts`:
    - `defines the same variables in the light and the dark set`: parse the `:root { ... }` block and the `:root[data-theme='dark'] { ... }` block into name to value maps; assert the two key sets are equal and contain every name in the table above.
    - `maps every colour variable to a Tailwind colour`: for each colour variable, the file contains `--color-<name>: var(--<name>)` inside the `@theme inline` block.
    - `has the radii and the page title size`: `--radius-control: 6px`, `--radius-card: 10px`, `--radius-window: 8px`, `--text-page: 22px`.
    - `declares the dark colour scheme`: the dark block contains `color-scheme: dark`.
  - `contrast.test.ts`: a `contrast(a, b)` helper (WCAG relative luminance), values read from the two parsed blocks. For both themes assert at least 4.5 for these pairs (foreground / background): `ink/paper`, `ink/surface`, `muted/surface`, `muted/paper`, `muted/input`, `muted/indigo-tint`, `muted/need-bg`, `muted/bad-bg`, `muted/why`, `indigo/indigo-tint`, `indigo/surface`, `indigo/paper`, `moss/surface`, `moss-ink/moss-tint`, `ochre-ink/ochre-tint`, `ochre-ink/surface`, `ochre-ink/paper`, `ochre-ink/need-bg`, `crimson/crimson-tint`, `crimson/surface`, `crimson/paper`, `crimson/bad-bg`, `textbox-ink/textbox`, and `#ffffff` on `indigo-solid`. (These were measured when the spec was written and all pass.) Include one failing-case test: `contrast('#777777', '#ffffff')` is below 4.5, so the helper can fail.
  - `guards.test.ts`: walk `frontend/src` (`readdirSync(dir, { recursive: true })`), read every `.ts` and `.tsx` file that is not a test (`*.test.ts`, `*.test.tsx`) and not under `styles/` or `test/`, and assert none contains: `/\bbg-indigo\b(?!-)/` (a solid fill must use `bg-indigo-solid`), `/\btext-ochre\b(?!-)/` (use `text-ochre-ink`), `/#[0-9a-fA-F]{6}\b/` (no hard-coded hex). Each assertion lists the offending file names in its failure message.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/styles` Expected: FAIL (variables missing, `bg-indigo` and `text-ochre` found).
- [ ] **Step 3: Rewrite `tokens.css`.** Keep `@import "tailwindcss"`. Put the whole light column in `:root`, the dark column in `:root[data-theme='dark']` (with `color-scheme: dark`; `:root` gets `color-scheme: light`). Extend `@theme inline` with a `--color-<name>: var(--<name>)` line for every colour variable (keep the existing ones). In `@theme` set `--radius-control: 6px`, add `--radius-card: 10px`, set `--radius-window: 8px`, `--text-page: 22px`. Keep the font, text sizes and `@layer base` as they are, with one change to the header comment (it says "Supervisor"; say "Paper Soft"). Keep the `[[Tn]]` and message-window monospace note.
- [ ] **Step 4: Fix what the guard test names.** `primaryButton` in `components/common/buttons.ts` becomes `${buttonClass} border-indigo-solid bg-indigo-solid text-white`. Replace the solid fills `bg-indigo` with `bg-indigo-solid` in: `components/projects/ImportPanel.tsx` (also its `border-indigo` becomes `border-indigo-solid` and `text-surface` becomes `text-white`), `components/run/ActivityLog.tsx`, `components/run/RunHeader.tsx`, `components/run/RunSidebar.tsx`, `components/lines/MessageWindow.tsx`, `pages/ProjectsPage.tsx`, `pages/PatchPage.tsx` (including `bg-indigo/60` becoming `bg-indigo-solid/60`). Replace every `text-ochre` with `text-ochre-ink`. Leave `border-l-indigo`, `text-indigo`, `bg-indigo-tint`, `border-indigo` on outlines and `bg-ochre`/`border-ochre` bars as they are.
- [ ] **Step 5: Run the guard tests and the whole suite.** Run: `cd frontend && npx vitest run src/styles && npm test` Expected: PASS. Fix any existing test that pinned a changed class (`text-ochre`, `bg-indigo`), changing the assertion to the new class.
- [ ] **Step 6: Commit.**

```bash
git add frontend/src
git commit -m "feat: Paper Soft tokens, a dark set, and guards for contrast and solid fills"
```

---

### Task 2: Card, Pill and ScrollRegion

**Files:**
- Create: `frontend/src/components/common/Card.tsx`, `Pill.tsx`, `ScrollRegion.tsx`, and `Card.test.tsx`, `Pill.test.tsx`, `ScrollRegion.test.tsx` beside them
- Modify: `frontend/src/styles/tokens.css` (the `.scroll-thin` rules)

**Interfaces:**
- Produces:
  - `export function Card(props: { as?: 'div' | 'section' | 'aside'; className?: string; children: ReactNode } & HTMLAttributes<HTMLElement>): JSX.Element` renders the element with `rounded-card border border-rule bg-surface` plus `className`, passing the other props (for example `aria-label`, `aria-labelledby`) through.
  - `export type PillTone = 'neutral' | 'indigo' | 'moss' | 'ochre' | 'crimson'` and `export function Pill(props: { tone?: PillTone; icon?: LucideIcon; className?: string; children: ReactNode }): JSX.Element`: an inline-flex chip `h-[22px] items-center gap-1.5 rounded-full px-2.5 text-meta font-medium whitespace-nowrap`; the icon is `size-3.5` with `aria-hidden`. Tone classes: neutral `bg-paper text-muted`, indigo `bg-indigo-tint text-indigo`, moss `bg-moss-tint text-moss-ink`, ochre `bg-ochre-tint text-ochre-ink`, crimson `bg-crimson-tint text-crimson`. The default tone is `neutral`.
  - `export function ScrollRegion(props: { label: string; className?: string; children: ReactNode; onScroll?: UIEventHandler<HTMLDivElement>; innerRef?: Ref<HTMLDivElement> }): JSX.Element`: a `div` with `role="region"`, `aria-label={label}`, `tabIndex={0}`, classes `min-h-0 overflow-y-auto scroll-thin` plus `className`; `onScroll` and `innerRef` are passed to the div.

- [ ] **Step 1: Write the failing tests.**
  - `Card.test.tsx`: renders its children in a `div` by default; `as="section"` renders a `section`; the classes `rounded-card`, `border-rule` and `bg-surface` are present and a `className` is added to them; `aria-label` reaches the element (found with `getByLabelText`).
  - `Pill.test.tsx`: for each of the five tones the element has exactly that tone's two classes and none of another tone's; the default is neutral; `icon` renders an `svg` with `aria-hidden="true"` before the text.
  - `ScrollRegion.test.tsx`: `getByRole('region', { name: 'Live log' })` is found, has `tabindex="0"` and the classes `overflow-y-auto`, `min-h-0`, `scroll-thin`; `fireEvent.scroll` calls `onScroll` once; `innerRef` as an object ref ends up pointing at the element, and as a callback ref is called with it.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/common` Expected: FAIL (modules not found).
- [ ] **Step 3: Implement the three components** as specified above; add to `tokens.css` a `.scroll-thin` rule set: `scrollbar-width: thin; scrollbar-color: var(--rule) transparent;` and the WebKit equivalent (`::-webkit-scrollbar { width: 10px }`, a `::-webkit-scrollbar-thumb` with `background: var(--rule); border-radius: 999px; border: 2px solid transparent; background-clip: content-box`).
- [ ] **Step 4: Run them to verify they pass.** Run: `cd frontend && npx vitest run src/components/common` Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add frontend/src
git commit -m "feat: Card, Pill and ScrollRegion building blocks"
```

---

### Task 3: Theme code, the first-paint script and the switch

**Files:**
- Create: `frontend/src/theme.ts`, `frontend/src/theme.test.ts`, `frontend/src/indexHtml.test.ts`, `frontend/src/components/layout/ThemeSwitch.tsx`, `ThemeSwitch.test.tsx`
- Modify: `frontend/index.html`

**Interfaces:**
- Produces:
  - `export type Theme = 'light' | 'dark'`, `export const THEME_KEY = 'gt-theme'`.
  - `export function getInitialTheme(): Theme`: the saved value when it is `'light'` or `'dark'`, else dark when `window.matchMedia?.('(prefers-color-scheme: dark)').matches`, else light. Storage that throws, a missing `matchMedia`, and a saved value that is neither are all treated as "nothing saved" and never throw.
  - `export function applyTheme(theme: Theme): void`: sets `document.documentElement.dataset.theme` and tries to save under `THEME_KEY` (a failure to save is ignored).
  - `export function ThemeSwitch(): JSX.Element`: a `role="group"` named "Theme" with two buttons, Light and Dark, each `aria-pressed`; its state starts from `document.documentElement.dataset.theme` (set by the inline script), falling back to `getInitialTheme()`; a click calls `applyTheme` and updates the state.
  - The inline script in `index.html` (before any stylesheet or module script) sets `document.documentElement.dataset.theme` with the same rule as `getInitialTheme`, in plain ES5, using the same key.

- [ ] **Step 1: Write the failing tests.**
  - `theme.test.ts`: `getInitialTheme` returns the saved `dark` and the saved `light` (stub `localStorage` with `vi.stubGlobal`); ignores a saved `purple`; with nothing saved follows `matchMedia` dark and light; with `localStorage.getItem` throwing it falls back to the system value; with `window.matchMedia` undefined it returns `light`. `applyTheme('dark')` sets `document.documentElement.dataset.theme` to `dark` and writes `gt-theme`; with `setItem` throwing it still sets the attribute and does not throw.
  - `indexHtml.test.ts`: read `frontend/index.html`; the inline script is the first `<script>` without `src`, appears before the `type="module"` script, contains the text of the key (`THEME_KEY`, imported from `./theme`, so the test asserts `gt-theme` appears in the script) and no `import` or arrow function; run its text with `new Function(text)()` after stubbing `localStorage` and `matchMedia`, and assert `document.documentElement.dataset.theme` for: saved dark, a saved junk value with a system dark, `getItem` throwing with a system dark (must be dark), no `matchMedia` (must be light).
  - `ThemeSwitch.test.tsx`: shows two buttons; the one matching the attribute is `aria-pressed="true"`; clicking Dark sets the attribute to `dark`, saves it, and flips the pressed states; clicking Light flips back.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/theme.test.ts src/indexHtml.test.ts src/components/layout/ThemeSwitch.test.tsx` Expected: FAIL.
- [ ] **Step 3: Implement** `theme.ts` and `ThemeSwitch.tsx` to the signatures above, and add the inline script to `index.html` as the first element after `<meta charset>`: a small IIFE that reads the key in one `try`, reads `matchMedia` in a separate `try`, validates the saved value, and sets the attribute (keeping the two reads separate is what makes a throwing storage fall back to the system theme). Style `ThemeSwitch` like the mock's rail footer: a muted "Theme" label on the left, a `rounded-control border border-rule bg-paper p-0.5` segmented control on the right whose pressed button is `bg-surface font-medium text-ink`.
- [ ] **Step 4: Run them to verify they pass.** Same command. Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add frontend/index.html frontend/src
git commit -m "feat: theme code, a first-paint script and a Light and Dark switch"
```

---

### Task 4: Run status and the run card

**Files:**
- Create: `frontend/src/components/layout/useRunStatus.ts`, `useRunStatus.test.ts`, `RunCard.tsx`, `RunCard.test.tsx`

**Interfaces:**
- Consumes: `getLatestJob(slug): Promise<JobOut>` and `ApiError` from `services/api` (a 404 means no run yet), and `JobOut` from `types.ts` (`status`, `stage`, `stats.lines_processed`, `files[].total`).
- Produces:
  - `export interface RunStatus { state: 'idle' | 'running' | 'paused' | 'unknown'; stage: string; processed: number; total: number }`.
  - `export function runStatusOf(job: JobOut | null): RunStatus`: `null`, or a status that is not queued, running or paused, is `idle`; `queued` and `running` are `running`; `paused` is `paused`; `stage` is `job.stage`; `processed` is `job.stats.lines_processed`; `total` is the sum of `job.files[].total`.
  - `export function useRunStatus(slug: string, key?: string, pollMs = 3000): RunStatus`: starts `unknown`; reads `getLatestJob` on mount and whenever `slug` or `key` changes; a 404 gives `idle`; any other error gives `unknown`; while the state is `running` or `paused` it reads again every `pollMs`; when `idle` or `unknown` it does not poll; a response that arrives after the slug changed or the component unmounted is ignored and no timer is left behind.
  - `export function RunCard(props: { slug: string; status: RunStatus }): JSX.Element | null`: `null` when the state is `idle` or `unknown`; otherwise a `Link` to `/p/${slug}/run` showing a dot (indigo and `motion-safe:animate-pulse` when running, ochre when paused), the text "Running" or "Paused", the stage with a capital first letter on the right (muted), a 6px `rounded-full` progress bar (`role="progressbar"`, `aria-label="Run progress"`, `aria-valuemin={0}`, `aria-valuemax={total}`, `aria-valuenow={processed}`, filled with `bg-indigo-solid`), and under it "x of y lines" with `toLocaleString('en-US')` numbers ("Starting" when `total` is 0). The card has `rounded-card border border-rule bg-paper p-3`.

- [ ] **Step 1: Write the failing tests.** Use `vi.useFakeTimers()` and `vi.spyOn(api, 'getLatestJob')`; the `job()` factory from `test/factories.ts`.
  - `runStatusOf`: null is idle; `running`, `queued` map to running; `paused` to paused; `done`, `done_with_errors`, `failed`, `cancelled` to idle; `total` sums the files; `processed` comes from the stats.
  - `useRunStatus` (with `renderHook`): starts `unknown` then `running` after the read resolves; polls again after `pollMs` while running (the spy is called twice); stops polling once a read returns a `done` job (advance the timers further and the spy is not called again); a rejected `new ApiError(404, null)` gives `idle`; another rejection gives `unknown` and does not poll; changing `key` reads again; changing `slug` ignores the late response of the old slug (resolve the first read after rerendering with the second slug and assert the state is the second slug's); after `unmount`, `vi.getTimerCount()` is 0.
  - `RunCard` (inside a `MemoryRouter`): renders nothing for `idle` and for `unknown`; for running it shows "Running", "Draft", a progressbar with the right `aria-valuenow` and `aria-valuemax`, "1,420 of 3,580 lines", and a link with `href="/p/s/run"`; paused shows "Paused"; total 0 shows "Starting".
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/layout/useRunStatus.test.ts src/components/layout/RunCard.test.tsx` Expected: FAIL.
- [ ] **Step 3: Implement** `runStatusOf`, `useRunStatus` (a `setTimeout` chain inside an effect keyed on `slug` and `key`, with a `current` flag cleared in the cleanup, as `ProjectShell` does for its reads) and `RunCard`.
- [ ] **Step 4: Run them to verify they pass.** Same command. Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add frontend/src/components/layout
git commit -m "feat: a run status hook and the run card"
```

---

### Task 5: The nav rail and the shell

**Files:**
- Modify: `frontend/src/components/layout/NavRail.tsx`, `NavRail.test.tsx`, `ProjectShell.tsx`, `ProjectShell.test.tsx`

**Interfaces:**
- Consumes: `useRunStatus` and `RunCard` (Task 4), `ThemeSwitch` (Task 3), `useLocation` from react-router.
- Produces: `NavRail({ slug, project })` with the same props as today. It builds its links from one `const items: Item[]` array (`Item { to: string; label: string; icon: LucideIcon; count?: number }`) so U1e can add one entry. No subtitle line. The run card shows only when the status is running or paused and the current path is not the Run page.

- [ ] **Step 1: Write the failing tests** (and update the existing ones). In both test files add a default `beforeEach(() => vi.spyOn(api, 'getLatestJob').mockRejectedValue(new api.ApiError(404, null)))` so no test touches the network.
  - `NavRail.test.tsx`: keep the existing needs-you test; add: the subtitle is gone (`screen.queryByText(/Kirikiri|[\d,]+ lines/)` is null; do not use a bare `/lines/i`, which would match the "All lines" link); the count pill is absent when `needs_you` is 0 and present with `29`; the order of links is Run, Needs you, All lines, Patch, Settings, then "All projects"; the active link has `bg-indigo-tint` and no left-border class; with `getLatestJob` resolving a running job and the route `/p/s/lines`, `getByRole('progressbar', { name: 'Run progress' })` is found; on the route `/p/s/run` it is not; with the job `done` it is not; the theme switch is present (`getByRole('group', { name: 'Theme' })`).
  - `ProjectShell.test.tsx`: the existing tests still pass with the default stub; add one that renders the shell on `/p/s/needs-you` with a running job and finds the run card.
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/components/layout` Expected: FAIL.
- [ ] **Step 3: Implement.** In `NavRail.tsx`: drop the subtitle and the `engine` and `total` lines that fed it (keep reading `needs_you`); the header is just the project title (`h1`, `text-pane font-semibold`, `px-4 py-4`, no bottom border). Link class: `flex h-8 items-center gap-2 rounded-control px-2.5 text-body`; active `bg-indigo-tint text-indigo font-medium`, inactive `text-muted hover:bg-paper`; the list sits in a `px-2` container with `gap-0.5`. The count renders only when it is above 0, as `<span className="min-w-5 rounded-full bg-ochre-tint px-1.5 text-center text-meta font-semibold text-ochre-ink">`. The footer (`mt-auto border-t border-rule px-2 py-2`) holds, in order: the `RunCard` (when it should show), the "All projects" link in the same link class, and `ThemeSwitch`. `NavRail` calls `useRunStatus(slug, pathname)` and hides the card when `pathname` starts with `/p/${slug}/run`. Keep `w-52` and `border-r border-rule bg-surface`. In `ProjectShell.tsx` set `main` to `min-w-0 flex-1 overflow-auto bg-paper`.
- [ ] **Step 4: Run them to verify they pass, then the whole suite.** Run: `cd frontend && npx vitest run src/components/layout && npm test` Expected: PASS. Any other test that renders `NavRail` or `ProjectShell` gets the same default stub.
- [ ] **Step 5: Commit.**

```bash
git add frontend/src
git commit -m "feat: the new nav rail with a run card and the theme switch"
```

---

### Task 6: Patch and Projects pages on cards

**Files:**
- Modify: `frontend/src/pages/PatchPage.tsx`, `PatchPage.test.tsx`, `ProjectsPage.tsx`, `ProjectsPage.test.tsx`

**Interfaces:**
- Consumes: `Card`, `ThemeSwitch`.
- Produces: no new names. Run, All lines, Needs you and Settings are not re-laid out here (U1b to U1e do that); they only get the token-level changes of Task 1.

- [ ] **Step 1: Write the failing tests.**
  - `PatchPage.test.tsx`: `getByRole('region', { name: 'Build and install' })` has the class `rounded-card`; the page heading "Patch" is outside any `rounded-card` element.
  - `ProjectsPage.test.tsx`: `getByRole('region', { name: 'Projects' })` has the class `rounded-card`; `getByRole('group', { name: 'Theme' })` is on the page (the Projects page has no nav rail, so it carries its own switch).
- [ ] **Step 2: Run them to verify they fail.** Run: `cd frontend && npx vitest run src/pages/PatchPage.test.tsx src/pages/ProjectsPage.test.tsx` Expected: FAIL.
- [ ] **Step 3: Implement.** `PatchPage`: replace the root `<div className="h-full bg-surface">` and the bordered `header` with a root `flex min-h-full flex-col gap-3 bg-paper p-5` holding the `h2` (`text-page font-semibold`) and then each existing section (`WhatShips`, "Build and install", and the others) wrapped in `<Card as="section" ...>` with `px-5 py-4` and keeping their `aria-labelledby`; remove the `border-b border-rule` dividers the sections used. `ProjectsPage`: the root keeps its `mx-auto max-w-5xl` width; the title row becomes a flex row with `ThemeSwitch` on the right; the projects `section` and `NewProjectFlow` are wrapped in `Card` (the section keeps `aria-labelledby="projects"`). Do not change any behaviour or copy.
- [ ] **Step 4: Run them to verify they pass, then the whole suite.** Run: `cd frontend && npm test` Expected: PASS.
- [ ] **Step 5: Commit.**

```bash
git add frontend/src
git commit -m "feat: Patch and Projects pages on cards, with the theme switch on Projects"
```

---

### Task 7: Theme end-to-end

**Files:**
- Create: `frontend/e2e/theme.spec.ts`

- [ ] **Step 1: Write the test.** A Playwright test that opens `http://127.0.0.1:8765/?token=e2e-token` (the Projects page, which has the switch), clicks the Dark button of the "Theme" group, expects `<html data-theme="dark">`, reloads the page, expects the attribute to still be `dark` before any click, and checks `getComputedStyle(document.body).backgroundColor` is `rgb(17, 21, 28)`; then clicks Light and expects `rgb(238, 241, 244)`. A second test emulates a dark system with `page.emulateMedia({ colorScheme: 'dark' })` in a fresh context with empty storage and expects `dark` on first load. It must not depend on the smoke test's project (the Projects page exists with no projects).
- [ ] **Step 2: Run it.** Run: `cd frontend && npm run e2e -- theme.spec.ts` Expected: PASS (Tasks 1 to 6 are already in place). To see that it can fail, temporarily remove the click on Dark and watch the colour assertion fail, then restore the click.
- [ ] **Step 3: Commit.**

```bash
git add frontend/e2e/theme.spec.ts
git commit -m "test: the theme survives a reload and follows the system on the first visit"
```

---

### Task 8: Whole-part checks, the owner's field check, docs

- [ ] **Step 1: Run every suite.** Run: `cd frontend && npm test && npm run lint && npm run build && npm run e2e`, then `cd ../backend && .venv/bin/python -m pytest` Expected: all PASS. Note the new frontend test count.
- [ ] **Step 2: Stop for the owner's D.C.5 field check.** Report that `U1a` is ready. The owner pulls, restarts the server on Windows, and checks in both themes: every screen (Run, Needs you, All lines, Patch, Settings, Projects) has softer corners and no unreadable text in dark; the Light and Dark switch in the rail works, survives a reload, and the first load of a new browser follows the system setting; during a run the run card shows on every page except Run, with the right "x of y lines", and opens Run; the Needs you count pill is gone at 0. Do not go on until the owner reports.
- [ ] **Step 3: After the check passes, update the docs.** Do not touch the spec (its Status line is changed only by U1e2, the last plan). In `docs/superpowers/plans/2026-10-23-master-plan.md` mark the U1a bullet done with the date and add one line of what was built, linking this plan. In `AGENTS.md` add U1a to the Done line; set the Next line to **U1b** (Run and All lines, plan `docs/superpowers/plans/2026-10-25-ui-redesign-u1b-run-and-all-lines.md`), then the rest of U1 in order (U1c, U1d1, U1d2, U1e1, U1e2), then M2c (the line now says "five parts"; there are seven plans); refresh the frontend test count with the number measured in Step 1 (the backend count is unchanged; do not invent numbers); add any limit the check found under "Known limits".

```bash
git add docs AGENTS.md
git commit -m "docs: U1a done, field-checked on D.C.5"
```
