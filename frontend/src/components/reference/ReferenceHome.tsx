import type { JSX } from 'react'
import type { ReferenceState } from '../../types'
import { InUseCard } from './InUseCard'
import { RunCards } from './RunCards'
import { WaitingForYou } from './WaitingForYou'

/** Under the title of the Reference page: one column where the page is narrow, else what waits at the left and the other cards at the right. */
export function ReferenceHome({ slug, state, changeKey }: { slug: string; state: ReferenceState | null; changeKey: number }): JSX.Element {
  return (
    <div className="@container">
      <div className="grid grid-cols-1 items-start gap-3.5 @min-[720px]:grid-cols-[minmax(0,1fr)_300px] @min-[1000px]:grid-cols-[minmax(0,1fr)_360px]">
        <WaitingForYou slug={slug} state={state} changeKey={changeKey} />
        <div className="flex min-w-0 flex-col gap-3.5">
          <RunCards slug={slug} state={state} />
          <InUseCard slug={slug} inUse={state?.in_use ?? null} />
        </div>
      </div>
    </div>
  )
}
