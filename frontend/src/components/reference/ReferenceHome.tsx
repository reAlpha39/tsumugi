import type { JSX } from 'react'
import type { ReferenceState } from '../../types'
import { InUseCard } from './InUseCard'
import { RunCards } from './RunCards'

/** Under the title of the Reference page: one column where the page is narrow, else the cards at the right. */
export function ReferenceHome({ slug, state }: { slug: string; state: ReferenceState | null }): JSX.Element {
  return (
    <div className="@container">
      <div className="grid grid-cols-1 items-start gap-3.5 @min-[720px]:grid-cols-[minmax(0,1fr)_300px] @min-[1000px]:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex min-w-0 flex-col gap-3.5 @min-[720px]:col-start-2">
          <RunCards slug={slug} state={state} />
          <InUseCard inUse={state?.in_use ?? null} />
        </div>
      </div>
    </div>
  )
}
