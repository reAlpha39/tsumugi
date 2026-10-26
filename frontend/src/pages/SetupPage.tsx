import { useEffect, useRef, useState, type JSX } from 'react'
import { primaryButton } from '../components/common/buttons'
import type { Chip } from '../components/common/FilterChips'
import { isTyping } from '../components/common/isTyping'
import { ProposalDetail } from '../components/setup/ProposalDetail'
import { ProposalList } from '../components/setup/ProposalList'
import { SetupHeader } from '../components/setup/SetupHeader'
import {
  acceptAllProposals,
  acceptProposal,
  ApiError,
  getProposals,
  rejectProposal,
  rejectRemaining,
  restoreProposal,
  startPrepare,
  stopJob,
} from '../services/api'
import type { PrepareJob, Proposal, ProposalEdit, ProposalsOut, ProposalStatus } from '../types'

const TABS = [{ key: 'glossary', label: 'Glossary' }] as const
type TabKey = (typeof TABS)[number]['key']

function nextSelection(
  prevFilter: string,
  prevItems: Proposal[],
  newItems: Proposal[],
  currentId: number,
): number | null {
  const at = prevItems.findIndex((i) => i.id === currentId)
  if (at >= 0) {
    for (let i = at + 1; i < newItems.length; i++) {
      if (newItems[i].status === prevFilter) return newItems[i].id
    }
    for (let i = 0; i < at; i++) {
      if (newItems[i].status === prevFilter) return newItems[i].id
    }
  }
  const current = newItems.find((i) => i.id === currentId)
  if (current && current.status === prevFilter) return currentId
  return null
}

export function SetupPage({ slug }: { slug: string }): JSX.Element | null {
  const [job, setJob] = useState<PrepareJob | null>(null)
  const [counts, setCounts] = useState<Record<ProposalStatus, number>>({
    pending: 0,
    accepted: 0,
    rejected: 0,
  })
  const [items, setItems] = useState<Proposal[]>([])
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [filter, setFilter] = useState<ProposalStatus>('pending')
  const [activeTab, setActiveTab] = useState<TabKey>('glossary')

  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)

  const filterRef = useRef(filter)
  useEffect(() => {
    filterRef.current = filter
  }, [filter])

  const applyProposals = (data: ProposalsOut) => {
    setJob(data.job)
    setCounts(data.counts)
    setItems(data.items)
    setSelectedId((prev) => {
      const currentFilter = filterRef.current
      if (prev === null) {
        const first = data.items.find((i) => i.status === currentFilter)
        return first?.id ?? data.items[0]?.id ?? null
      }
      const kept = data.items.some((i) => i.id === prev && i.status === currentFilter)
      if (kept) return prev
      const first = data.items.find((i) => i.status === currentFilter)
      return first?.id ?? null
    })
  }

  useEffect(() => {
    let current = true
    getProposals(slug, activeTab).then(
      (data) => {
        if (!current) return
        setJob(data.job)
        setCounts(data.counts)
        setItems(data.items)
        const selected =
          data.items.find((i) => i.status === 'pending')?.id ?? data.items[0]?.id ?? null
        setSelectedId(selected)
        setLoaded(true)
        setFailed(false)
      },
      () => {
        if (!current) return
        setFailed(true)
      },
    )
    return () => {
      current = false
    }
  }, [slug, activeTab])

  useEffect(() => {
    const isRunning = job?.status === 'queued' || job?.status === 'running'
    if (!isRunning) return

    let timer: ReturnType<typeof setTimeout> | null = null
    let cancelled = false

    const poll = async () => {
      try {
        const data = await getProposals(slug, activeTab)
        if (cancelled) return
        applyProposals(data)
        if (data.job?.status === 'queued' || data.job?.status === 'running') {
          timer = setTimeout(poll, 2000)
        }
      } catch {
        if (!cancelled && (job?.status === 'queued' || job?.status === 'running')) {
          timer = setTimeout(poll, 2000)
        }
      }
    }

    timer = setTimeout(poll, 2000)

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [slug, job?.status, activeTab])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const step = e.key === 'j' || e.key === 'J' ? 1 : e.key === 'k' || e.key === 'K' ? -1 : 0
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return

      const filtered = items.filter((i) => i.status === filter)
      const at = filtered.findIndex((i) => i.id === selectedId)
      if (at < 0) {
        if (filtered.length > 0) setSelectedId(filtered[0].id)
        return
      }
      const next = filtered[at + step]
      if (next) setSelectedId(next.id)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [items, filter, selectedId])

  const handleRun = async () => {
    if (busy) return
    setBusy(true)
    setActionError(null)
    try {
      await startPrepare(slug)
      const data = await getProposals(slug, activeTab)
      applyProposals(data)
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not start prepare.'
      setActionError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleStop = async () => {
    if (busy || !job) return
    setBusy(true)
    setActionError(null)
    try {
      await stopJob(slug, job.id)
      const data = await getProposals(slug, activeTab)
      applyProposals(data)
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not stop prepare.'
      setActionError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleAccept = async (edit: ProposalEdit) => {
    if (busy || selectedId === null) return
    const id = selectedId
    setBusy(true)
    setError(null)
    try {
      const updated = await acceptProposal(slug, id, edit)
      setItems((prevItems) => {
        const nextItems = prevItems.map((item) => (item.id === id ? updated : item))
        const nextPending = nextItems.filter((i) => i.status === 'pending').length
        const nextAccepted = nextItems.filter((i) => i.status === 'accepted').length
        const nextRejected = nextItems.filter((i) => i.status === 'rejected').length
        setCounts({ pending: nextPending, accepted: nextAccepted, rejected: nextRejected })
        const nextId = nextSelection(filter, prevItems, nextItems, id)
        setSelectedId(nextId)
        return nextItems
      })
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not accept proposal.'
      setError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleReject = async () => {
    if (busy || selectedId === null) return
    const id = selectedId
    setBusy(true)
    setError(null)
    try {
      const updated = await rejectProposal(slug, id)
      setItems((prevItems) => {
        const nextItems = prevItems.map((item) => (item.id === id ? updated : item))
        const nextPending = nextItems.filter((i) => i.status === 'pending').length
        const nextAccepted = nextItems.filter((i) => i.status === 'accepted').length
        const nextRejected = nextItems.filter((i) => i.status === 'rejected').length
        setCounts({ pending: nextPending, accepted: nextAccepted, rejected: nextRejected })
        const nextId = nextSelection(filter, prevItems, nextItems, id)
        setSelectedId(nextId)
        return nextItems
      })
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not reject proposal.'
      setError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleRestore = async () => {
    if (busy || selectedId === null) return
    const id = selectedId
    setBusy(true)
    setError(null)
    try {
      const updated = await restoreProposal(slug, id)
      setItems((prevItems) => {
        const nextItems = prevItems.map((item) => (item.id === id ? updated : item))
        const nextPending = nextItems.filter((i) => i.status === 'pending').length
        const nextAccepted = nextItems.filter((i) => i.status === 'accepted').length
        const nextRejected = nextItems.filter((i) => i.status === 'rejected').length
        setCounts({ pending: nextPending, accepted: nextAccepted, rejected: nextRejected })
        const nextId = nextSelection(filter, prevItems, nextItems, id)
        setSelectedId(nextId)
        return nextItems
      })
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not restore proposal.'
      setError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleAcceptAll = async () => {
    if (busy) return
    setBusy(true)
    setActionError(null)
    try {
      const res = await acceptAllProposals(slug)
      setStatusMessage(`${res.accepted} accepted, ${res.skipped} skipped`)
      const data = await getProposals(slug, activeTab)
      applyProposals(data)
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not accept all proposals.'
      setActionError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleRejectRemaining = async () => {
    if (busy) return
    setBusy(true)
    setActionError(null)
    try {
      await rejectRemaining(slug)
      const data = await getProposals(slug, activeTab)
      applyProposals(data)
    } catch (err) {
      const msg =
        err instanceof ApiError && err.detail
          ? err.detail
          : err instanceof Error
            ? err.message
            : 'Could not reject remaining proposals.'
      setActionError(msg)
    } finally {
      setBusy(false)
    }
  }

  const handleFilterChange = (nextFilter: string) => {
    setError(null)
    const newFilter = nextFilter as ProposalStatus
    setFilter(newFilter)
    const filtered = items.filter((i) => i.status === newFilter)
    const isKept = filtered.some((i) => i.id === selectedId)
    setSelectedId(isKept ? selectedId : (filtered[0]?.id ?? null))
  }

  if (failed && !loaded) {
    return <p className="p-6 text-body text-crimson">Could not load proposals.</p>
  }
  if (!loaded) return null

  if (items.length === 0 && !job) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3.5 p-5">
        <div>
          <h1 className="text-page font-semibold">Setup</h1>
          <p className="mt-2 text-body text-muted">No proposals yet.</p>
        </div>
        <div>
          <button
            type="button"
            className={primaryButton}
            onClick={handleRun}
            disabled={busy}
          >
            Run prepare
          </button>
        </div>
        {actionError && (
          <p role="alert" className="text-body text-crimson">
            {actionError}
          </p>
        )}
      </div>
    )
  }

  const chips: Chip[] = [
    { key: 'pending', label: 'Pending', count: counts.pending },
    { key: 'accepted', label: 'Accepted', count: counts.accepted },
    { key: 'rejected', label: 'Rejected', count: counts.rejected },
  ]

  const filteredItems = items.filter((i) => i.status === filter)
  const selectedProposal = filteredItems.find((i) => i.id === selectedId) ?? null

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5">
      <SetupHeader
        job={job}
        pendingCount={counts.pending}
        hasProposals={items.length > 0}
        busy={busy}
        onRun={handleRun}
        onStop={handleStop}
        onAcceptAll={handleAcceptAll}
        onRejectRemaining={handleRejectRemaining}
      />

      {actionError && (
        <p role="alert" className="text-body text-crimson">
          {actionError}
        </p>
      )}

      {statusMessage && (
        <div role="status" className="rounded-control border border-rule bg-surface px-4 py-2 text-body">
          {statusMessage}
        </div>
      )}

      <div role="tablist" aria-label="Setup tabs" className="flex items-center gap-1 border-b border-rule">
        {TABS.map((tab) => {
          const isActive = activeTab === tab.key
          const pending = counts.pending
          return (
            <button
              key={tab.key}
              role="tab"
              aria-selected={isActive}
              type="button"
              className={`flex items-center gap-2 border-b-2 px-3 py-2 text-body font-medium ${
                isActive
                  ? 'border-indigo-solid text-indigo'
                  : 'border-transparent text-muted hover:text-ink'
              }`}
              onClick={() => setActiveTab(tab.key)}
            >
              <span>{tab.label}</span>
              <span
                className={`min-w-5 rounded-full px-1.5 text-center text-meta font-semibold ${
                  pending > 0 ? 'bg-ochre-tint text-ochre-ink' : 'bg-paper text-muted'
                }`}
              >
                {pending}
              </span>
            </button>
          )
        })}
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-[380px_1fr] gap-3.5">
        <ProposalList
          items={filteredItems}
          selectedId={selectedId}
          onSelect={(id) => {
            setError(null)
            setSelectedId(id)
          }}
          chips={chips}
          filter={filter}
          onFilter={handleFilterChange}
        />
        {selectedProposal ? (
          <ProposalDetail
            key={selectedProposal.id}
            item={selectedProposal}
            busy={busy}
            error={error}
            onAccept={handleAccept}
            onReject={handleReject}
            onRestore={handleRestore}
          />
        ) : null}
      </div>
    </div>
  )
}
