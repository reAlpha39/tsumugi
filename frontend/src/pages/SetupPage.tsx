import { useCallback, useEffect, useRef, useState, type JSX, type KeyboardEvent as ReactKeyboardEvent } from 'react'
import { useAssistantChanges, useAssistantFocus } from '../components/assistant/assistantContext'
import { BusyButton } from '../components/common/BusyButton'
import { primaryButton, secondaryButton } from '../components/common/buttons'
import type { Chip } from '../components/common/FilterChips'
import { isTyping } from '../components/common/isTyping'
import { ProposalDetail } from '../components/setup/ProposalDetail'
import { isEditedSince } from '../components/setup/live'
import { ProposalList } from '../components/setup/ProposalList'
import { AuditPanel } from '../components/setup/AuditPanel'
import { FlaggedItems } from '../components/setup/FlaggedItems'
import { PendingForms } from '../components/setup/PendingForms'
import { AuditTermsButton, SetupHeader } from '../components/setup/SetupHeader'
import {
  acceptAllProposals,
  acceptProposal,
  ApiError,
  getProposals,
  rejectProposal,
  rejectRemaining,
  restoreProposal,
  rollbackProposal,
  startAudit,
  startPrepare,
  stopJob,
} from '../services/api'
import type {
  AuditJob,
  GlossaryProposal,
  PrepareJob,
  Proposal,
  ProposalEdit,
  ProposalKind,
  ProposalsOut,
  ProposalStatus,
} from '../types'

type TabKey = ProposalKind | 'audit' | 'forms' | 'flagged'
// These tabs list their own rows; the proposal queue and its detail pane stay out.
const isOwnTab = (key: TabKey) => key === 'audit' || key === 'forms' || key === 'flagged'
// In the panel grid an own tab scrolls inside its row, as the proposal list does, so a long list keeps the header
// in view and the page's padding below its last row.
const OWN_TAB_PANEL = 'min-h-0 overflow-y-auto'
const TABS: { key: TabKey; label: string }[] = [
  { key: 'glossary', label: 'Glossary' },
  { key: 'character', label: 'Characters' },
  { key: 'style_guide', label: 'Style guide' },
  { key: 'audit', label: 'Audit' },
  { key: 'forms', label: 'Forms' },
  { key: 'flagged', label: 'Flagged' },
]

const PANEL_ID = 'setup-tabpanel'
const tabId = (key: TabKey) => `setup-tab-${key}`

// 'edited' is a view over accepted proposals, not a status of its own.
type QueueFilter = ProposalStatus | 'edited'
// A flagged glossary proposal waits on the Flagged tab; a flagged character or style guide proposal has no
// card there, so it waits in its own tab's Pending queue (its row says Flagged, its detail the reason).
const flaggedWaitsInTab = (kind: ProposalKind) => kind !== 'glossary'
const inFilter = (item: Proposal, filter: QueueFilter) => {
  if (filter === 'edited') return isEditedSince(item)
  if (filter === 'pending' && item.status === 'flagged') return flaggedWaitsInTab(item.kind)
  return item.status === filter
}

const NO_COUNTS: Record<ProposalStatus, number> = { pending: 0, flagged: 0, accepted: 0, rejected: 0 }

function nextSelection(
  prevFilter: QueueFilter,
  prevItems: Proposal[],
  newItems: Proposal[],
  currentId: number,
): number | null {
  const at = prevItems.findIndex((i) => i.id === currentId)
  if (at >= 0) {
    for (let i = at + 1; i < newItems.length; i++) {
      if (inFilter(newItems[i], prevFilter)) return newItems[i].id
    }
    for (let i = 0; i < at; i++) {
      if (inFilter(newItems[i], prevFilter)) return newItems[i].id
    }
  }
  const current = newItems.find((i) => i.id === currentId)
  if (current && inFilter(current, prevFilter)) return currentId
  return null
}

function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError && err.detail) return err.detail
  if (err instanceof Error) return err.message
  return fallback
}

function isFlaggedGlossary(item: Proposal): item is GlossaryProposal {
  return item.status === 'flagged' && item.kind === 'glossary'
}

function countStatuses(list: Proposal[]): Record<ProposalStatus, number> {
  return {
    pending: list.filter((i) => i.status === 'pending').length,
    flagged: list.filter((i) => i.status === 'flagged').length,
    accepted: list.filter((i) => i.status === 'accepted').length,
    rejected: list.filter((i) => i.status === 'rejected').length,
  }
}

export function SetupPage({ slug }: { slug: string }): JSX.Element | null {
  const [job, setJob] = useState<PrepareJob | null>(null)
  const [counts, setCounts] = useState<Record<ProposalStatus, number>>(NO_COUNTS)
  const [pendingByKind, setPendingByKind] = useState<Record<ProposalKind, number>>({
    glossary: 0,
    character: 0,
    style_guide: 0,
  })
  const [flaggedByKind, setFlaggedByKind] = useState<Record<ProposalKind, number>>({
    glossary: 0,
    character: 0,
    style_guide: 0,
  })
  const [total, setTotal] = useState(0)
  const [pendingFormsCount, setPendingFormsCount] = useState(0)
  // ponytail: the judge only flags glossary proposals; read the other kinds too if it ever flags them.
  const [flaggedProposals, setFlaggedProposals] = useState<GlossaryProposal[]>([])
  const [entryFlagCount, setEntryFlagCount] = useState(0)
  const [auditWaiting, setAuditWaiting] = useState(0)
  const [auditJob, setAuditJob] = useState<AuditJob | null>(null)
  const [auditRefreshKey, setAuditRefreshKey] = useState(0)
  const auditRunning = auditJob?.status === 'queued' || auditJob?.status === 'running'
  const [items, setItems] = useState<Proposal[]>([])
  // The tab whose proposals `items` holds. After a tab switch the old rows stay, busy, until the new kind lands.
  const [itemsKind, setItemsKind] = useState<TabKey | null>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [filter, setFilter] = useState<QueueFilter>('pending')
  const [activeTab, setActiveTab] = useState<TabKey>('glossary')

  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)

  const stale = !isOwnTab(activeTab) && itemsKind !== activeTab
  // A failed load leaves nothing worth holding on to: the old kind's rows would sit under the wrong tab.
  const dead = stale && failed
  const shownItems = dead ? [] : items
  const shownCounts = dead ? NO_COUNTS : counts

  const filterRef = useRef(filter)
  useEffect(() => {
    filterRef.current = filter
  }, [filter])
  const itemsRef = useRef(items)
  useEffect(() => {
    itemsRef.current = items
  }, [items])
  // The tab that is active right now, read by every request that comes back later.
  const activeTabRef = useRef<TabKey>('glossary')
  const itemsKindRef = useRef<TabKey | null>(null)
  const loadSeq = useRef(0)

  const applyProposals = useCallback((data: ProposalsOut, kind: TabKey) => {
    const sameKind = itemsKindRef.current === kind
    itemsKindRef.current = kind
    setItemsKind(kind)
    setJob(data.job)
    setCounts(data.counts)
    setPendingByKind(data.pending_by_kind)
    setFlaggedByKind(data.flagged_by_kind)
    setTotal(data.total)
    setItems(data.items)
    setSelectedId((previous) => {
      const prev = sameKind ? previous : null
      const currentFilter = filterRef.current
      if (prev === null) {
        const first = data.items.find((i) => inFilter(i, currentFilter))
        return first?.id ?? data.items[0]?.id ?? null
      }
      const kept = data.items.some((i) => i.id === prev && inFilter(i, currentFilter))
      if (kept) return prev
      const first = data.items.find((i) => inFilter(i, currentFilter))
      return first?.id ?? null
    })
  }, [])

  // Loads the tab that is active now. A reply is applied only when it is the newest
  // request and still belongs to the active tab; otherwise it is dropped (null).
  const reload = useCallback(async (): Promise<ProposalsOut | null> => {
    const kind = activeTabRef.current
    if (isOwnTab(kind)) return null
    const seq = ++loadSeq.current
    const isCurrent = () => seq === loadSeq.current && kind === activeTabRef.current
    try {
      const data = await getProposals(slug, kind)
      if (!isCurrent()) return null
      applyProposals(data, kind)
      if (kind === 'glossary') setFlaggedProposals(data.items.filter(isFlaggedGlossary))
      setLoaded(true)
      setFailed(false)
      return data
    } catch {
      if (isCurrent()) setFailed(true)
      return null
    }
  }, [slug, applyProposals])

  useEffect(() => {
    void reload()
    return () => {
      loadSeq.current += 1
    }
  }, [reload, activeTab])


  useEffect(() => {
    const isRunning = job?.status === 'queued' || job?.status === 'running'
    if (!isRunning) return

    let timer: ReturnType<typeof setTimeout> | null = null
    let cancelled = false

    const poll = async () => {
      const data = await reload()
      if (cancelled) return
      // A dropped or failed reply says nothing about the job, so keep polling.
      if (!data || data.job?.status === 'queued' || data.job?.status === 'running') {
        timer = setTimeout(poll, 2000)
      }
    }

    timer = setTimeout(poll, 2000)

    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [reload, job?.status, activeTab])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const step = e.key === 'j' || e.key === 'J' ? 1 : e.key === 'k' || e.key === 'K' ? -1 : 0
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target) || stale) return

      const filtered = items.filter((i) => inFilter(i, filter))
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
  }, [items, filter, selectedId, stale])

  const handleRun = async (includeDeclined = false) => {
    if (busy) return
    setBusy(true)
    setActionError(null)
    try {
      await startPrepare(slug, includeDeclined)
      await reload()
    } catch (err) {
      setActionError(errorMessage(err, 'Could not start prepare.'))
    } finally {
      setBusy(false)
    }
  }

  const handleAudit = async () => {
    if (busy) return
    setBusy(true)
    setActionError(null)
    try {
      await startAudit(slug)
      handleTabClick('audit')
      setAuditRefreshKey((key) => key + 1)
    } catch (err) {
      setActionError(errorMessage(err, 'Could not start the term audit.'))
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
      await reload()
    } catch (err) {
      setActionError(errorMessage(err, 'Could not stop prepare.'))
    } finally {
      setBusy(false)
    }
  }

  const changeProposal = async (
    id: number,
    call: (id: number) => Promise<Proposal>,
    fallback: string,
  ) => {
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      const updated = await call(id)
      if (updated.kind !== activeTabRef.current) {
        // The owner moved to another tab; the rows on screen are not this proposal's list.
        await reload()
        return
      }
      const prevItems = itemsRef.current
      const nextItems = prevItems.map((item) => (item.id === id ? updated : item))
      setItems(nextItems)
      const nextCounts = countStatuses(nextItems)
      setCounts(nextCounts)
      setPendingByKind((prev) => ({ ...prev, [updated.kind]: nextCounts.pending }))
      setFlaggedByKind((prev) => ({ ...prev, [updated.kind]: nextCounts.flagged }))
      setSelectedId(nextSelection(filter, prevItems, nextItems, id))
    } catch (err) {
      setError(errorMessage(err, fallback))
    } finally {
      setBusy(false)
    }
  }

  const handleAccept = (id: number, edit: ProposalEdit) =>
    changeProposal(id, (i) => acceptProposal(slug, i, edit), 'Could not accept proposal.')

  const handleReject = (id: number) =>
    changeProposal(id, (i) => rejectProposal(slug, i), 'Could not reject proposal.')

  const handleRestore = (id: number) =>
    changeProposal(id, (i) => restoreProposal(slug, i), 'Could not restore proposal.')

  const handleRollback = (id: number) =>
    changeProposal(id, (i) => rollbackProposal(slug, i), 'Could not roll back proposal.')

  // Proposals settled on the Flagged tab move the badges; the queue itself reloads when its tab opens.
  const refreshBadges = useCallback(async () => {
    try {
      const data = await getProposals(slug, 'glossary')
      setPendingByKind(data.pending_by_kind)
      setFlaggedByKind(data.flagged_by_kind)
      setTotal(data.total)
      setFlaggedProposals(data.items.filter(isFlaggedGlossary))
    } catch {
      // The badges catch up the next time a tab loads.
    }
  }, [slug])

  const handleAcceptAll = async () => {
    if (busy) return
    setBusy(true)
    setActionError(null)
    try {
      const res = await acceptAllProposals(slug)
      setStatusMessage(`${res.accepted} accepted, ${res.skipped} skipped`)
      await reload()
    } catch (err) {
      setActionError(errorMessage(err, 'Could not accept all proposals.'))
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
      await reload()
    } catch (err) {
      setActionError(errorMessage(err, 'Could not reject remaining proposals.'))
    } finally {
      setBusy(false)
    }
  }

  const handleTabClick = (nextTab: TabKey) => {
    if (nextTab === activeTabRef.current) return
    activeTabRef.current = nextTab
    setActiveTab(nextTab)
    // Characters have nothing to be edited since; an Edited since filter would leave an empty queue.
    if (nextTab === 'character' && filterRef.current === 'edited') setFilter('accepted')
    if (nextTab === 'flagged') void refreshBadges() // the queue behind it may have changed since it was last read
    setError(null)
  }

  const handleTabKeyDown = (e: ReactKeyboardEvent<HTMLButtonElement>, index: number) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return
    const last = TABS.length - 1
    const target =
      e.key === 'ArrowRight'
        ? (index + 1) % TABS.length
        : e.key === 'ArrowLeft'
          ? (index + last) % TABS.length
          : e.key === 'Home'
            ? 0
            : e.key === 'End'
              ? last
              : null
    if (target === null) return
    e.preventDefault()
    handleTabClick(TABS[target].key)
    document.getElementById(tabId(TABS[target].key))?.focus()
  }

  const waitingIn = (kind: ProposalKind) =>
    (pendingByKind[kind] ?? 0) + (flaggedWaitsInTab(kind) ? flaggedByKind[kind] ?? 0 : 0)

  const renderTabs = () => (
    <div role="tablist" aria-label="Reference tabs" className="flex items-center gap-1 border-b border-rule">
      {TABS.map((tab, index) => {
        const isActive = activeTab === tab.key
        const pending = tab.key === 'audit' ? auditWaiting : tab.key === 'forms' ? pendingFormsCount : tab.key === 'flagged' ? flaggedProposals.length + entryFlagCount : waitingIn(tab.key)
        return (
          <button
            key={tab.key}
            id={tabId(tab.key)}
            role="tab"
            aria-selected={isActive}
            aria-controls={PANEL_ID}
            tabIndex={isActive ? 0 : -1}
            type="button"
            className={`flex items-center gap-2 border-b-2 px-3 py-2 text-body font-medium ${isActive ? 'border-indigo-solid text-indigo' : 'border-transparent text-muted hover:text-ink'}`}
            onClick={() => handleTabClick(tab.key)}
            onKeyDown={(e) => handleTabKeyDown(e, index)}
          >
            <span>{tab.label}</span>
            <span className={`min-w-5 rounded-full px-1.5 text-center text-meta font-semibold ${pending > 0 ? 'bg-ochre-tint text-ochre-ink' : 'bg-paper text-muted'}`}>
              {pending}
            </span>
          </button>
        )
      })}
    </div>
  )

  const handleFilterChange = (nextFilter: string) => {
    setError(null)
    const newFilter = nextFilter as QueueFilter
    setFilter(newFilter)
    const filtered = shownItems.filter((i) => inFilter(i, newFilter))
    const isKept = filtered.some((i) => i.id === selectedId)
    setSelectedId(isKept ? selectedId : (filtered[0]?.id ?? null))
  }

  // The proposal the detail pane shows (the one the assistant is told about).
  const shownId = isOwnTab(activeTab) || stale ? undefined : items.find((i) => i.id === selectedId && inFilter(i, filter))?.id
  useAssistantFocus({ proposal_id: shownId })
  useAssistantChanges(() => void reload())

  if (failed && !loaded) {
    return <p className="p-6 text-body text-crimson">Could not load proposals.</p>
  }
  if (!loaded) return null

  const loadAlert = failed && (
    <div className="flex items-center gap-3">
      <p role="alert" className="text-body text-crimson">
        Could not load proposals.
      </p>
      <BusyButton className={secondaryButton} onClick={() => reload()}>
        Retry
      </BusyButton>
    </div>
  )

  // The same tree for an empty Reference and a filled one, so the own tabs keep their state when proposals arrive.
  const noProposals = total === 0 && !job

  const chips: Chip[] = [
    { key: 'pending', label: 'Pending', count: shownCounts.pending + (activeTab === 'glossary' ? 0 : shownCounts.flagged) },
    { key: 'accepted', label: 'Accepted', count: shownCounts.accepted },
    { key: 'rejected', label: 'Rejected', count: shownCounts.rejected },
    ...(activeTab === 'character'
      ? []
      : [{ key: 'edited', label: 'Edited since', count: shownItems.filter(isEditedSince).length }]),
  ]

  const acceptAllCount = (pendingByKind.glossary ?? 0) + (pendingByKind.character ?? 0)
  // Reject remaining takes the pending and the flagged ones alike.
  const pendingCount =
    (pendingByKind.glossary ?? 0) +
    (pendingByKind.character ?? 0) +
    (pendingByKind.style_guide ?? 0) +
    (flaggedByKind.glossary ?? 0) +
    (flaggedByKind.character ?? 0) +
    (flaggedByKind.style_guide ?? 0)

  const filteredItems = shownItems.filter((i) => inFilter(i, filter))
  const selectedProposal = filteredItems.find((i) => i.id === selectedId) ?? null

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5">
      {noProposals ? (
        // Same row as SetupHeader, so Scan sits where Rescan will once proposals arrive.
        <header className="flex flex-wrap items-center gap-4 border-b border-rule pb-4">
          <div>
            <h1 className="whitespace-nowrap text-page font-semibold">Reference</h1>
            <p className="text-meta text-muted">No proposals yet.</p>
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <AuditTermsButton className={secondaryButton} running={auditRunning} disabled={busy} onClick={handleAudit} />
            <BusyButton className={primaryButton} onClick={() => handleRun(false)} disabled={busy || auditRunning}>
              Scan
            </BusyButton>
          </div>
        </header>
      ) : (
        <SetupHeader
          job={job}
          pendingCount={pendingCount}
          acceptAllCount={acceptAllCount}
          hasProposals={total > 0}
          busy={busy}
          onRun={() => handleRun(false)}
          onRunDeclined={() => handleRun(true)}
          onStop={handleStop}
          onAcceptAll={handleAcceptAll}
          onRejectRemaining={handleRejectRemaining}
          onAudit={handleAudit}
          auditRunning={auditRunning}
        />
      )}

      {actionError && (
        <p role="alert" className="text-body text-crimson">
          {actionError}
        </p>
      )}

      {!noProposals && statusMessage && (
        <div role="status" className="rounded-control border border-rule bg-surface px-4 py-2 text-body">
          {statusMessage}
        </div>
      )}

      {renderTabs()}

      {loadAlert}

      <div
        id={PANEL_ID}
        role="tabpanel"
        aria-labelledby={tabId(activeTab)}
        aria-busy={stale && !dead}
        inert={stale && !dead}
        className={`grid min-h-0 flex-1 gap-3.5 ${selectedProposal ? 'grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[380px_minmax(0,1fr)]' : 'grid-cols-1'}${stale && !dead ? ' opacity-60' : ''}`}
      >
        <div className={OWN_TAB_PANEL} hidden={activeTab !== 'audit'}><AuditPanel key={slug} slug={slug} refreshKey={auditRefreshKey} onWaitingCount={setAuditWaiting} onJobChange={setAuditJob} /></div>
        <div className={OWN_TAB_PANEL} hidden={activeTab !== 'forms'}><PendingForms slug={slug} onCountChange={setPendingFormsCount} /></div>
        <div className={OWN_TAB_PANEL} hidden={activeTab !== 'flagged'}><FlaggedItems slug={slug} proposals={flaggedProposals} onFlagCount={setEntryFlagCount} onProposalsChange={refreshBadges} /></div>
        {!isOwnTab(activeTab) && !noProposals && <>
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
            slug={slug}
            key={selectedProposal.id}
            item={selectedProposal}
            busy={busy}
            error={error}
            onAccept={handleAccept}
            onReject={handleReject}
            onRestore={handleRestore}
            onRollback={handleRollback}
          />
        ) : null}
        </>}
      </div>
    </div>
  )
}
