import type { JSX } from 'react'
import type { ReferenceState } from '../../types'
import { Decisions } from './Decisions'
import { InUseCard } from './InUseCard'
import { MissingDetails } from './MissingDetails'
import { RunCards } from './RunCards'
import { useReferenceHome } from './useReferenceHome'
import { useWaiting } from './useWaiting'

// Fills the window; under 1000 px of width the columns stack and the page scrolls.
const COLUMNS = 'grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)_340px] grid-rows-[minmax(0,1fr)] gap-3 max-[1000px]:flex max-[1000px]:flex-col'

/** Under the title of the Reference page: the decisions at the left, the cards at the right. */
export function ReferenceHome({ slug, state, changeKey }: { slug: string; state: ReferenceState | null; changeKey: number }): JSX.Element {
  const waiting = useWaiting(slug, state, changeKey)
  const { data, hasFailed } = useReferenceHome(slug, state, changeKey)
  return (
    <div className={COLUMNS}>
      <Decisions slug={slug} waiting={waiting} added={data?.added ?? null} hasAddedFailed={hasFailed} />
      {/* A window too low for the cards scrolls this column, not the page. */}
      <div className="flex min-h-0 min-w-0 flex-col gap-3 overflow-y-auto scroll-thin max-[1000px]:overflow-visible">
        <InUseCard slug={slug} inUse={state?.in_use ?? null} />
        <RunCards slug={slug} state={state} />
        {/* Only the state knows whether there are characters, so the rows wait for it too. */}
        <MissingDetails slug={slug} rows={state && data ? data.missing : null} hasCharacters={(state?.in_use.characters ?? 0) > 0} hasFailed={hasFailed} />
      </div>
    </div>
  )
}
