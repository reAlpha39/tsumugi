import type { JSX } from 'react'
import { EllipsisMenu, MENU_ITEM } from '../common/EllipsisMenu'

export interface MoreMenuProps {
  declined: number
  rejectAll: number
  askDisabled: boolean
  rejectDisabled: boolean
  onAsk: () => void
  onReject: () => void
}

/** The ⋯ menu of the Reference header: the two actions that rarely apply. */
export function MoreMenu({ declined, rejectAll, askDisabled, rejectDisabled, onAsk, onReject }: MoreMenuProps): JSX.Element {
  return (
    <EllipsisMenu>
      <button type="button" role="menuitem" disabled={askDisabled} className={MENU_ITEM} onClick={onAsk}>
        Ask declined terms again{' '}
        <span className="text-meta text-muted">{declined}</span>
      </button>
      <button type="button" role="menuitem" disabled={rejectDisabled} className={`${MENU_ITEM} text-crimson`} onClick={onReject}>
        Reject all waiting{' '}
        <span className="text-meta text-muted">{rejectAll > 0 ? rejectAll : ''}</span>
      </button>
    </EllipsisMenu>
  )
}
