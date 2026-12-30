/**
 * Whether a modal dialog covers the page, so the page's own hotkeys must stay quiet.
 * A native <dialog> (the phone navigation drawer) counts; a non-modal role=dialog (the assistant panel) does not.
 */
export const dialogOpen = (): boolean =>
  document.querySelector('[role="alertdialog"], [role="dialog"][aria-modal="true"], dialog[open]') !== null
