import { useMemo, type JSX } from 'react'
import { getProposals, getStyleGuideHistory, restoreProposal, restoreStyleGuideVersion } from '../../services/api'
import type { StyleGuideHistoryOut, StyleGuideProposal } from '../../types'
import { useAssistantFocus } from '../assistant/assistantContext'
import { GuideHistory } from './GuideHistory'
import { GuideText } from './GuideText'
import type { TabProps } from './referenceUrl'
import { charCount, meterLabel } from './styleGuideText'
import { useTabData } from './useTabData'

interface StyleGuideSources {
  history: StyleGuideHistoryOut
  proposals: StyleGuideProposal[]
}

async function loadSources(slug: string): Promise<StyleGuideSources> {
  const [history, proposals] = await Promise.all([getStyleGuideHistory(slug), getProposals(slug, 'style_guide')])
  return { history, proposals: proposals.items.filter((p): p is StyleGuideProposal => p.kind === 'style_guide') }
}

const noIds = () => []

/** The open addition: pending or flagged, the lowest id. */
const waitingOf = (proposals: StyleGuideProposal[]): StyleGuideProposal | null =>
  proposals.filter((p) => p.status === 'pending' || p.status === 'flagged').reduce<StyleGuideProposal | null>(
    (lowest, p) => (lowest && lowest.id < p.id ? lowest : p),
    null,
  )

function Meter({ count, cut }: { count: number; cut: number }): JSX.Element {
  const full = count >= cut
  const percent = Math.min(100, (count / cut) * 100)
  return (
    <div className="flex items-center gap-3">
      <span className={`text-meta ${full ? 'text-crimson' : 'text-muted'}`}>{meterLabel(count, cut)}</span>
      <span aria-hidden="true" className="h-1 w-[120px] rounded-full bg-paper">
        <span className={`block h-1 rounded-full ${full ? 'bg-crimson' : 'bg-indigo-line'}`} style={{ width: `${percent}%` }} />
      </span>
    </div>
  )
}

export function StyleGuideTab({ slug, reloadKey, onChanged }: TabProps): JSX.Element {
  const { sources, failed, retry, busy, error, act } = useTabData({ slug, reloadKey, item: null, load: loadSources, idsOf: noIds, onChanged })
  const waiting = useMemo(() => (sources ? waitingOf(sources.proposals) : null), [sources])
  useAssistantFocus({ proposal_id: waiting?.id })

  const loadError = failed && (
    <div role="alert" className="flex items-center gap-3 text-body text-crimson">
      Could not load the style guide.
      <button type="button" onClick={retry} className="rounded-control border border-rule px-2.5 py-1 text-meta text-ink">Retry</button>
    </div>
  )
  if (!sources) return loadError || <p className="text-body text-muted">Loading…</p>

  const { style_guide: guide, cut } = sources.history
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      {error && <p role="alert" className="text-body text-crimson">{error}</p>}
      <section
        aria-label="Style guide"
        className="min-h-0 flex-1 overflow-y-auto rounded-card border border-rule bg-surface p-5 xl:grid xl:grid-cols-[minmax(0,76ch)_minmax(300px,1fr)] xl:gap-x-16"
      >
        <div className="min-w-0">
          <div className="mb-5 flex items-center justify-between gap-3">
            <Meter count={charCount(guide)} cut={cut} />
            {/* Edit joins here (Task 5) */}
          </div>
          {/* The waiting addition goes here (Task 4) */}
          <GuideText text={guide} highlight={[]} />
        </div>
        <GuideHistory
          items={sources.history.items}
          busy={busy}
          locked={false}
          onRestoreVersion={(id) => act(() => restoreStyleGuideVersion(slug, id))}
          onRestoreRejected={(proposalId) => act(() => restoreProposal(slug, proposalId))}
        />
      </section>
    </div>
  )
}
