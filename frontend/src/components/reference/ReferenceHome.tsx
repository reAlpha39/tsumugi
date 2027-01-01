import type { JSX } from 'react'
import type { ReferenceState } from '../../types'
import { COLUMNS } from '../common/columns'
import { Decisions } from './Decisions'
import { InUseCard } from './InUseCard'
import { MissingDetails } from './MissingDetails'
import { RunCards } from './RunCards'
import { useReferenceHome } from './useReferenceHome'
import { useWaiting } from './useWaiting'

/** Under the title of the Reference page: the decisions at the left, the cards at the right. */
export function ReferenceHome({ slug, state, changeKey }: { slug: string; state: ReferenceState | null; changeKey: number }): JSX.Element {
  const waiting = useWaiting(slug, state, changeKey)
  const { data, hasFailed } = useReferenceHome(slug, state, changeKey)
  return (
    <div className={COLUMNS}>
      <Decisions slug={slug} waiting={waiting} added={data?.added ?? null} hasAddedFailed={hasFailed} />
      {/* A window too low for the cards scrolls this column, not the page. */}
      <aside aria-label="Reference details" className="flex min-h-0 min-w-0 flex-col gap-3 overflow-y-auto scroll-thin max-[1000px]:overflow-visible">
        <InUseCard slug={slug} inUse={state?.in_use ?? null} />
        <RunCards slug={slug} state={state} />
        {/* Rows show once read; with none, only the state knows whether there are characters. */}
        <MissingDetails slug={slug} rows={data && (state || data.missing.length > 0) ? data.missing : null} hasCharacters={(state?.in_use.characters ?? 0) > 0} hasFailed={hasFailed} />
      </aside>
    </div>
  )
}
