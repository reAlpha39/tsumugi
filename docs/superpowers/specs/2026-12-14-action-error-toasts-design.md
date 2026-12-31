# Action errors as toasts

Date: 2026-12-14. Short design (small change: one new component, then a mechanical sweep).

## Why

When a click fails (Save, Accept, Delete, Run, Restore), the red error text sometimes appears far from the button, so the owner misses it. Examples: `ReferencePage`'s `actionError` sits at the top of the page, and `AllLinesPage`'s `notice` and `projectSave` sit away from the button that failed. A toast is on screen whatever the scroll.

## Goals

- Every **action error** shows as a toast. An action error is a failure message set by a request the owner started: a button click, a form submit or a keyboard shortcut.
- The inline red `<p role="alert">` for that error is removed, so the error never shows twice.

## Non-goals

These stay inline, as they are today:

- **Load failures**, such as "Could not load Reference." and its Retry button.
- **Lasting state**: "This character was deleted", "The runner X cannot be used", Auto-fix's failed note on a line, AGY usage's stale note, an import's `file:line reason`, a job's Error details.
- **Field-level messages** next to their field (`RunnerKeyField`, `GlossaryForms`).
- Success or info toasts. Add them when a need shows up.

## Anti-goals

- An error that fades before the owner reads it. Error toasts do not time out.
- Anything breaking the UI rules: no shadow, no gradient, no icon beyond Lucide `X`.

## Approaches

- **A. One global toast stack (picked).** A single `Toaster` in the app, and each action-error site calls one function. It's always visible, and it's one place to style.
- B. An error anchored under the clicked button. Closest to the button, but each site needs its position, and it can scroll out of view inside a card.
- C. No toast: move the far inline errors next to their buttons. Cheapest, but it's not what the owner asked for, and errors can still scroll away.

The owner picked A.

## Design

- **Store** (my call): a module-level store in `components/common/toast.ts`. It has `showError(message)`, `dismiss(id)`, and a `useToasts()` hook through `useSyncExternalStore`. It needs no context provider, so components and hooks can call it directly, and component tests need no wrapper. `src/test/setup.ts` clears the store after each test.
- **Toaster**: `components/common/Toaster.tsx`, rendered once in `App.tsx` so it covers project pages and the Projects home.
  - **Position**: fixed bottom-right, 16 px in from the edges. At 720 px and below it spans the width with 8 px margins.
  - **Order and limit**: newest at the bottom, at most 3 shown; an older one is dropped when a fourth arrives.
  - **Look**: a Paper Soft card (`bg-surface`, 10 px radius, 1 px `border-crimson`, no shadow), `text-body text-ink`, and the message wraps.
  - **Close**: an `X` button labelled "Dismiss" closes the toast.
  - **Repeats**: the same message as a toast already shown replaces it (moves it to the bottom) instead of stacking.
  - **Accessibility**: each toast has `role="alert"`.
  - **Stacking**: a z-index above the nav drawer, the assistant panel and the confirm dialogs.
  - **Timeout**: none.
- **Sweep**: in each of the 53 files that hold a `role="alert"`, an action-error `setError(detailMessage(...))` becomes `showError(detailMessage(...))`, and the inline `<p>` goes. Where one `error` state serves both a load and an action (for example `SampleLines`), split it: the load keeps its inline text, the action toasts. Where an error state also disables or clears something, keep that behaviour.
- **Tests**: component tests that assert an action error with `getByRole('alert')` render `<Toaster />` beside the component, or read the store. There are 143 such assertions, and not all of them are action errors. The e2e layout sweep gains one check: a toast at 390, 896 and 1440 px in Light and Dark.

## Left to the builder

- Sorting each of the 73 sites into action error or not, by the rule above. List the sites that are unclear in the plan for the owner.
- Whether a site's error should also clear when its next attempt starts (today many sites do `setError(null)` on retry). Suggested: leave earlier toasts; the owner closes them.

**Amended 2026-12-14 (owner):** toasts sit top-right (under the top bar on a phone) and go after 5 seconds; the same message again starts its 5 seconds over. While the pointer or keyboard focus is on the stack none goes; each gets its full 5 seconds again after both leave.

**Amended 2026-12-30 (owner):** every answer to a button is a toast, not only a failure. This replaces the "Success or info toasts" non-goal and the inline "Saved" texts. Two more things the non-goals kept inline are toasts now: Auto-fix's kept or failed note on a line, and the answers in `GlossaryForms`.

- **Tones**: error (`role="alert"`, crimson), warning (ochre), success (moss) and info (plain rule), the last three `role="status"`. Each has its own Lucide icon, so the tone does not rest on colour. `toast.ts` has one function per tone.
- **One press, one toast**, sent only after the server answered. Pause and Stop say what is under way ("Pausing the run."), because calls already sent still end. Reads (a search, a preview, random lines) say nothing.
- **Warning** is for a press that went through but not all the way: a saved edit that QC still refuses, a name saved but not linked, something another tab settled first. A press with nothing to do is info.
- **Naming**: a result that can arrive after the owner moved on (Re-translate, Auto-fix, a held approval) names its line. An instant, repeated action uses fixed text ("Line saved."), so it replaces its last toast instead of stacking.
- **Limit**: still three. A fourth drops the oldest success or info before any error or warning.
- **Position and width**: a toast is as wide as its text, up to 360 px. On a wide screen it sits 64 px from the top, below the page's own header buttons (the answer to Run must not cover Pause and Stop), and 20 px from the right edge, in line with the cards. Beside an open line's Close button in Scripts it steps left to 72 px, so it leaves that button free; the button carries `data-toast-beside`, and any other that needs the same can too. On a phone it stays under the top bar, 8 px from the right edge, so a short answer leaves "Back to list" free; a long one still spans the width.
- **Still inline**: load failures, text about one field, what a save still needs ("Import again below"), import and extraction results, and the assistant chat. A failed Build, Install, Uninstall or Launch does both: a short toast, and the reason with its fix in the card, because tool output and line lists do not fit a toast.
