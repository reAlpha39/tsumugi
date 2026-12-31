/** Brings the selected tab or the current sidebar item into view in its own scrolling list, sideways or up and down. */
export function revealTab(tab: HTMLElement | null): void {
  tab?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' }) // jsdom has no scrollIntoView
}
