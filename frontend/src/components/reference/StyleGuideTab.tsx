import { useEffect, useMemo, useState, type JSX } from 'react'
import {
  acceptProposal, getProposals, getStyleGuideHistory, rejectProposal, restoreProposal, restoreStyleGuideVersion,
} from '../../services/api'
import type { ProposalEdit, StyleGuideHistoryOut, StyleGuideProposal } from '../../types'
import { useAssistantFocus } from '../assistant/assistantContext'
import { useReportDirty } from '../settings/useDirty'
import { GuideAddition } from './GuideAddition'
import { GuideHistory } from './GuideHistory'
import { GuideText } from './GuideText'
import type { TabProps } from './referenceUrl'
import { charCount, meterLabel } from './styleGuideText'
import { ARRIVED_MS, useTabData } from './useTabData'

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

export function StyleGuideTab({ slug, reloadKey, onChanged, onDirtyChange }: TabProps): JSX.Element {
  const { sources, failed, retry, busy, error, act, leave, leavingId } = useTabData({ slug, reloadKey, item: null, load: loadSources, idsOf: noIds, onChanged })
  const waiting = useMemo(() => (sources ? waitingOf(sources.proposals) : null), [sources])
  useAssistantFocus({ proposal_id: waiting?.id })
  // Which control the last write came from: its error shows there.
  const [errorAt, setErrorAt] = useState<'addition' | 'history'>('addition')
  const [additionDirty, setAdditionDirty] = useState(false)
  useReportDirty(additionDirty, onDirtyChange)
  // The rules just added, with the guide as it was: they flash once a different guide text is shown.
  const [added, setAdded] = useState<{ rules: string[]; before: string } | null>(null)
  const guide = sources?.history.style_guide ?? ''
  const arrived = added !== null && guide !== added.before
  useEffect(() => {
    if (!arrived) return
    const timer = setTimeout(() => setAdded(null), ARRIVED_MS)
    return () => clearTimeout(timer)
  }, [arrived])

  const loadError = failed && (
    <div role="alert" className="flex items-center gap-3 text-body text-crimson">
      Could not load the style guide.
      <button type="button" onClick={retry} className="rounded-control border border-rule px-2.5 py-1 text-meta text-ink">Retry</button>
    </div>
  )
  if (!sources) return loadError || <p className="text-body text-muted">Loading…</p>

  const { cut } = sources.history
  const errorLine = error && <p role="alert" className="mb-3 text-body text-crimson">{error}</p>

  function addRules(proposal: StyleGuideProposal, edit?: ProposalEdit) {
    const rules = edit?.rules ?? proposal.payload.rules ?? []
    setErrorAt('addition')
    act(() => leave('addition', () => acceptProposal(slug, proposal.id, edit)), () => {
      setAdditionDirty(false)
      if (rules.length > 0) setAdded({ rules, before: guide })
    })
  }
  function reject(proposal: StyleGuideProposal) {
    setErrorAt('addition')
    act(() => leave('addition', () => rejectProposal(slug, proposal.id)))
  }
  function restore(call: () => Promise<unknown>) {
    setErrorAt('history')
    act(call)
  }
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <section
        aria-label="Style guide"
        className="min-h-0 flex-1 overflow-y-auto rounded-card border border-rule bg-surface p-5 xl:grid xl:grid-cols-[minmax(0,76ch)_minmax(300px,1fr)] xl:gap-x-16"
      >
        <div className="min-w-0">
          <div className="mb-5 flex items-center justify-between gap-3">
            <Meter count={charCount(guide)} cut={cut} />
            {/* Edit joins here (Task 5) */}
          </div>
          {errorAt === 'history' && errorLine}
          {waiting && (
            <GuideAddition
              key={waiting.id}
              slug={slug}
              proposal={waiting}
              leaving={leavingId === 'addition'}
              busy={busy}
              locked={false}
              error={errorAt === 'addition' ? error : null}
              onAdd={(edit) => addRules(waiting, edit)}
              onReject={() => reject(waiting)}
              onDirtyChange={setAdditionDirty}
            />
          )}
          <GuideText text={guide} highlight={arrived ? added.rules : []} />
        </div>
        <GuideHistory
          items={sources.history.items}
          busy={busy}
          locked={false}
          onRestoreVersion={(id) => restore(() => restoreStyleGuideVersion(slug, id))}
          onRestoreRejected={(proposalId) => restore(() => restoreProposal(slug, proposalId))}
        />
      </section>
    </div>
  )
}
