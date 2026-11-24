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
    <div className="flex items-center justify-between gap-1 max-[720px]:flex-col max-[720px]:items-start rounded-card border border-rule bg-surface px-4 py-2.5 text-body text-ink">
      <span>Reference not reviewed yet: {countText} waiting</span>
      <Link
        to={`/p/${slug}/reference`}
        className="font-medium text-indigo hover:underline"
      >
        Review in Reference
      </Link>
    </div>
  )
}
