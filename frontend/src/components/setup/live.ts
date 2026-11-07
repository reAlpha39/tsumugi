import type { Proposal } from '../../types'

/** An accepted glossary or style guide proposal whose live copy was edited since. */
export function isEditedSince(item: Proposal): boolean {
  if (item.status !== 'accepted') return false
  if (item.kind === 'glossary') return item.payload.live?.state === 'edited'
  if (item.kind === 'style_guide') return item.payload.live?.state === 'edited'
  return false
}
