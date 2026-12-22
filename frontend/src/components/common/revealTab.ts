/** Ref for the selected tab of a row that scrolls sideways on a phone: brings it into view when it becomes selected. */
export function revealTab(tab: HTMLElement | null): void {
  tab?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' }) // jsdom has no scrollIntoView
}
