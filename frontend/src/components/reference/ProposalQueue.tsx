import { useEffect, useRef, useState, type JSX } from 'react'
import { acceptProposal, ApiError, getProposals, rejectProposal, restoreProposal, rollbackProposal } from '../../services/api'
import type { Proposal, ProposalEdit, ProposalKind, ProposalStatus } from '../../types'
import { useAssistantFocus } from '../assistant/assistantContext'
import type { Chip } from '../common/FilterChips'
import { isTyping } from '../common/isTyping'
import { isEditedSince } from '../setup/live'
import { ProposalDetail } from '../setup/ProposalDetail'
import { ProposalList } from '../setup/ProposalList'
import type { TabProps } from './referenceUrl'
import { useLatestReply } from './useLatestReply'

// 'edited' is a view over accepted proposals, not a status of its own.
type QueueFilter = ProposalStatus | 'edited'

// A flagged proposal waits for the owner like a pending one.
const inFilter = (item: Proposal, filter: QueueFilter) => {
  if (filter === 'edited') return isEditedSince(item)
  if (filter === 'pending') return item.status === 'pending' || item.status === 'flagged'
  return item.status === filter
}

const errorMessage = (err: unknown, fallback: string) =>
  err instanceof ApiError && err.detail ? err.detail : err instanceof Error ? err.message : fallback

/** The row to select after `currentId` changed: the next one in the filter, else the first, else none. */
function nextSelection(filter: QueueFilter, prev: Proposal[], next: Proposal[], currentId: number): number | null {
  const at = prev.findIndex((i) => i.id === currentId)
  if (at >= 0) {
    for (const item of [...next.slice(at + 1), ...next.slice(0, at)]) {
      if (inFilter(item, filter)) return item.id
    }
  }
  const current = next.find((i) => i.id === currentId)
  return current && inFilter(current, filter) ? currentId : null
}

// ponytail: Parts C and D replace this queue with the Characters and Style guide tabs.
export function ProposalQueue({ slug, reloadKey, onChanged, kind }: TabProps & { kind: Exclude<ProposalKind, 'glossary'> }): JSX.Element | null {
  const [items, setItems] = useState<Proposal[]>([])
  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [filter, setFilter] = useState<QueueFilter>('pending')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const filterRef = useRef(filter)
  const itemsRef = useRef(items)
  useEffect(() => {
    filterRef.current = filter
    itemsRef.current = items
  })

  const [issueLoad] = useLatestReply(`${slug}:${kind}`)
  useEffect(() => {
    const apply = issueLoad()
    getProposals(slug, kind).then(
      (data) => {
        if (!apply()) return
        setItems(data.items)
        setSelectedId((prev) => {
          const f = filterRef.current
          if (prev !== null && data.items.some((i) => i.id === prev && inFilter(i, f))) return prev
          return data.items.find((i) => inFilter(i, f))?.id ?? null
        })
        setLoaded(true)
        setFailed(false)
      },
      () => apply() && setFailed(true),
    )
  }, [slug, kind, reloadKey, issueLoad])

  const filtered = items.filter((i) => inFilter(i, filter))
  const selected = filtered.find((i) => i.id === selectedId) ?? null
  useAssistantFocus({ proposal_id: selected?.id })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const step = e.key === 'j' || e.key === 'J' ? 1 : e.key === 'k' || e.key === 'K' ? -1 : 0
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return
      const at = filtered.findIndex((i) => i.id === selectedId)
      const next = at < 0 ? filtered[0] : filtered[at + step]
      if (next) setSelectedId(next.id)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const change = async (id: number, call: () => Promise<Proposal>, fallback: string) => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      const updated = await call()
      const prev = itemsRef.current
      const next = prev.map((i) => (i.id === id ? updated : i))
      setItems(next)
      setSelectedId(nextSelection(filterRef.current, prev, next, id))
      onChanged()
    } catch (err) {
      setError(errorMessage(err, fallback))
    } finally {
      setBusy(false)
    }
  }

  if (failed && !loaded) return <p role="alert" className="text-body text-crimson">Could not load proposals.</p>
  if (!loaded) return null

  const count = (f: QueueFilter) => items.filter((i) => inFilter(i, f)).length
  const chips: Chip[] = [
    { key: 'pending', label: 'Pending', count: count('pending') },
    { key: 'accepted', label: 'Accepted', count: count('accepted') },
    { key: 'rejected', label: 'Rejected', count: count('rejected') },
    ...(kind === 'style_guide' ? [{ key: 'edited', label: 'Edited since', count: count('edited') }] : []),
  ]

  return (
    <div className={`grid min-h-0 flex-1 gap-3.5 ${selected ? 'grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[380px_minmax(0,1fr)]' : 'grid-cols-1'}`}>
      <ProposalList
        items={filtered}
        selectedId={selectedId}
        onSelect={(id) => {
          setError(null)
          setSelectedId(id)
        }}
        chips={chips}
        filter={filter}
        onFilter={(key) => {
          const f = key as QueueFilter
          setError(null)
          setFilter(f)
          const inNew = items.filter((i) => inFilter(i, f))
          setSelectedId(inNew.some((i) => i.id === selectedId) ? selectedId : (inNew[0]?.id ?? null))
        }}
      />
      {selected ? (
        <ProposalDetail
          key={selected.id}
          slug={slug}
          item={selected}
          busy={busy}
          error={error}
          onAccept={(id: number, edit: ProposalEdit) => change(id, () => acceptProposal(slug, id, edit), 'Could not accept proposal.')}
          onReject={(id) => change(id, () => rejectProposal(slug, id), 'Could not reject proposal.')}
          onRestore={(id) => change(id, () => restoreProposal(slug, id), 'Could not restore proposal.')}
          onRollback={(id) => change(id, () => rollbackProposal(slug, id), 'Could not roll back proposal.')}
        />
      ) : null}
    </div>
  )
}
