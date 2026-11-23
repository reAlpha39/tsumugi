# Collapsible nav rail: design

Small change. Date: 2026-11-23.

## Why

On a wide screen (1280 px and up, Tailwind `xl`) the project nav rail is 208 px with labels. The owner wants that room back for the Scripts cards. Scripts lays out `300px | 1fr | 380px` (Scenes, Lines, Line card) at `xl`, so whatever the rail gives up goes to the Lines card.

## What changes

- A toggle at the bottom of the rail collapses it to the icon rail the app already shows between 721 and 1279 px (56 px wide, icons only, labels as tooltips, Triage count capped at `99+`, run mark and assistant dot kept, RunCard and project title hidden). Pressing it again expands it.
- The choice applies on every project page, not only Scripts, and is remembered per browser in `localStorage`, the way the theme and the assistant panel's open state already are. A failed `localStorage` read or write falls back to expanded and is not an error.
- The toggle shows only at 1280 px and up. Below that the rail is already compact, and at 720 px and below the top bar and drawer (`NavDrawer`) are unchanged.
- Scripts itself does not change. Its breakpoints follow the viewport, so the card count stays the same and the Lines card grows by about 152 px.

## Approaches

Collapsed form (owner's pick: A):

- **A. Collapse to the 56 px icon rail.** About 152 px back. Navigation stays one click away, and run status and the Triage count stay visible. The look already exists.
- **B. Hide the rail entirely.** About 208 px back. Run status, Triage count and the page links disappear until it is reopened, and the reopen button has to sit over the page header. Rejected: 56 px more room is not worth losing the status the rail carries.

How the collapsed state reaches the classes (my call; the builder may pick another if it proves awkward):

- **Custom Tailwind variant (picked).** Define a variant, for example `wide:`, that means "at `xl` and the rail is not collapsed" (a media query plus a `data-collapsed` attribute on the nav), and swap the rail's `xl:` classes for it. One class change per site; the compact styles stay the default.
- Literal class pairs chosen in JS (`collapsed ? 'hidden' : 'hidden xl:block'`) at each of the roughly ten sites. Works, but duplicates every responsive string.
- A `matchMedia` hook giving a `wide` boolean. Moves layout into JS and has to handle the first render.

## Details (my calls)

- Icon: lucide `PanelLeftClose` when expanded and `PanelLeftOpen` when collapsed. The accessible name and tooltip are "Collapse navigation" and "Expand navigation". It sits in the bottom group with Settings, All projects and the theme switch, styled like the other rail items.
- Storage key in the style of the existing keys, for example `gt-nav-collapsed`.
- Owner's UI rules apply: no animation on the width change (no gradients, shadows or motion added).

## Not in scope

- Per-page collapse, a keyboard shortcut, resizing the rail by dragging.
- Changing the Scripts grid (for example widening the Scenes card when there is room).

## Checks

- `NavRail.test.tsx`: the toggle collapses and expands, the choice survives a remount, a throwing `localStorage` leaves the rail expanded.
- `e2e/layout.spec.ts`: at 1440 px with the rail collapsed, every page has no horizontal overflow and the rail is 56 px. Check Light and Dark.
