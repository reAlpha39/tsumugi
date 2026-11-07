import type { Proposal } from '../../types'

/** An accepted glossary or style guide proposal whose live copy was edited since. */
export function isEditedSince(item: Proposal): boolean {
  if (item.status !== 'accepted') return false
  return item.kind !== 'character' && item.payload.live?.state === 'edited'
}
