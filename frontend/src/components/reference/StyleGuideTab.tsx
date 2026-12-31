import { useEffect, useMemo, useState, type JSX } from 'react'
import {
  acceptProposal, getProposals, getStyleGuideHistory, rejectProposal, restoreProposal, restoreStyleGuideVersion, updateProject,
} from '../../services/api'
import type { ContextProposal, ProposalEdit, StyleGuideHistoryOut, StyleGuideProposal } from '../../types'
import { useAssistantFocus } from '../assistant/assistantContext'
import { NoticeBox } from '../common/NoticeBox'
import { WaitBars } from '../common/WaitBars'
import { secondaryButton } from '../common/buttons'
import { useReportDirty } from '../settings/useDirty'
import { GuideAddition } from './GuideAddition'
import { GuideContext } from './GuideContext'
import { GuideEditor } from './GuideEditor'
import { GuideHistory } from './GuideHistory'
import { GuideText } from './GuideText'
import type { TabProps } from './referenceUrl'
import { charCount, meterLabel } from './styleGuideText'
import { ARRIVED_MS, useTabData } from './useTabData'

interface StyleGuideSources {
  history: StyleGuideHistoryOut
  proposals: StyleGuideProposal[]
  contexts: ContextProposal[]
}

async function loadSources(slug: string): Promise<StyleGuideSources> {
  const [history, proposals, contexts] = await Promise.all([
    getStyleGuideHistory(slug), getProposals(slug, 'style_guide'), getProposals(slug, 'context'),
  ])
  return {
    history,
    proposals: proposals.items.filter((p): p is StyleGuideProposal => p.kind === 'style_guide'),
    contexts: contexts.items.filter((p): p is ContextProposal => p.kind === 'context'),
  }
}

const noIds = () => []

/** The open proposal: pending or flagged, the lowest id. */
const waitingOf = <T extends { id: number; status: string }>(proposals: T[]): T | null =>
  proposals.filter((p) => p.status === 'pending' || p.status === 'flagged').reduce<T | null>(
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
  const { sources, isLoading, failed, retry, busy, act, leave, leavingId } = useTabData({ slug, reloadKey, item: null, load: loadSources, idsOf: noIds, onChanged })
  const waiting = useMemo(() => (sources ? waitingOf(sources.proposals) : null), [sources])
  const waitingContext = useMemo(() => (sources ? waitingOf(sources.contexts) : null), [sources])
  useAssistantFocus({ proposal_id: waiting?.id })
  const [contextDirty, setContextDirty] = useState(false)
  // Which control the last write came from: its error shows there.
  const [additionDirty, setAdditionDirty] = useState(false)
  const [editorDirty, setEditorDirty] = useState(false)
  const [editing, setEditing] = useState(false)
  const [draftCount, setDraftCount] = useState(0) // the meter counts the draft while editing
  useReportDirty(additionDirty || contextDirty || editorDirty, onDirtyChange)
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
    <NoticeBox tone="error" action={<button type="button" onClick={retry} className={secondaryButton}>Retry</button>}>
      Could not load the style guide.
    </NoticeBox>
  )

  function addRules(proposal: StyleGuideProposal, edit?: ProposalEdit) {
    const rules = edit?.rules ?? proposal.payload.rules ?? []
    setAdded(null)
    act('Accepted.', () => leave('addition', () => acceptProposal(slug, proposal.id, edit)), () => {
      setAdditionDirty(false)
      if (rules.length > 0) setAdded({ rules, before: guide })
    })
  }
  function reject(proposal: StyleGuideProposal) {
    setAdded(null)
    act('Rejected.', () => leave('addition', () => rejectProposal(slug, proposal.id)))
  }
  function acceptContext(proposal: ContextProposal, edit?: ProposalEdit) {
    setAdded(null)
    act('Accepted.', () => leave('context', () => acceptProposal(slug, proposal.id, edit)), () => setContextDirty(false))
  }
  function rejectContext(proposal: ContextProposal) {
    setAdded(null)
    act('Rejected.', () => leave('context', () => rejectProposal(slug, proposal.id)), () => setContextDirty(false))
  }
  function restore(call: () => Promise<unknown>) {
    setAdded(null)
    act('Restored.', call)
  }
  function startEdit() {
    setDraftCount(charCount(guide))
    setEditing(true)
  }
  function cancelEdit() {
    setEditorDirty(false)
    setEditing(false)
  }
  function save(text: string) {
    setAdded(null)
    act('Style guide saved.', () => updateProject(slug, { style_guide: text }), () => {
      setEditorDirty(false)
      setEditing(false)
    })
  }
  return (
    <div aria-busy={isLoading} className="flex min-h-0 flex-1 flex-col gap-3">
      {loadError}
      <section
        aria-label="Style guide"
        className="min-h-0 flex-1 overflow-y-auto rounded-card border border-rule bg-surface p-5 xl:grid xl:grid-cols-[minmax(0,76ch)_minmax(300px,1fr)] xl:gap-x-16"
      >
        <div className="min-w-0">
          <div className="mb-5 flex items-center justify-between gap-3">
            {sources && <Meter count={editing ? draftCount : charCount(guide)} cut={sources.history.cut} />}
            {/* Off until the guide is read: a save would replace it with nothing. */}
            {!editing && <button type="button" disabled={busy || !sources} onClick={startEdit} className={`${secondaryButton} ml-auto`}>Edit</button>}
          </div>
          {waitingContext && (
            <GuideContext
              key={waitingContext.id}
              proposal={waitingContext}
              leaving={leavingId === 'context'}
              busy={busy}
              locked={editing}
              onAccept={(edit) => acceptContext(waitingContext, edit)}
              onReject={() => rejectContext(waitingContext)}
              onDirtyChange={setContextDirty}
            />
          )}
          {waiting && (
            <GuideAddition
              key={waiting.id}
              slug={slug}
              proposal={waiting}
              leaving={leavingId === 'addition'}
              busy={busy}
              locked={editing}
              onAdd={(edit) => addRules(waiting, edit)}
              onReject={() => reject(waiting)}
              onDirtyChange={setAdditionDirty}
            />
          )}
          {editing ? (
            <GuideEditor
              initial={guide}
              busy={busy}
              onSave={save}
              onCancel={cancelEdit}
              onDirtyChange={setEditorDirty}
              onDraftChange={(text) => setDraftCount(charCount(text))}
            />
          ) : sources ? (
            <GuideText text={guide} highlight={arrived ? added.rules : []} />
          ) : isLoading && <WaitBars rows={8} />}
        </div>
        <GuideHistory
          items={sources?.history.items ?? []}
          busy={busy}
          locked={editing}
          onRestoreVersion={(id) => restore(() => restoreStyleGuideVersion(slug, id))}
          onRestoreRejected={(proposalId) => restore(() => restoreProposal(slug, proposalId))}
        />
      </section>
    </div>
  )
}
