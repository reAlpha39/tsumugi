import type { JSX } from 'react'
import { Link } from 'react-router'

export function SetupNote({
  slug,
  pending,
}: {
  slug: string
  pending: number
}): JSX.Element | null {
  if (pending <= 0) return null

  const countText = pending === 1 ? '1 proposal' : `${pending} proposals`

  return (
    <div
      role="status"
      className="flex items-center justify-between rounded-card border border-rule bg-surface px-4 py-2.5 text-body text-ink"
    >
      <span>Setup not reviewed yet: {countText} waiting</span>
      <Link
        to={`/p/${slug}/setup`}
        className="font-medium text-indigo hover:underline"
      >
        Review in Setup
      </Link>
    </div>
  )
}
