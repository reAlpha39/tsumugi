import { useEffect, useState, type JSX } from 'react'
import { Link } from 'react-router'
import { useAssistantChanges, useAssistantFocus } from '../components/assistant/assistantContext'
import { BusyButton } from '../components/common/BusyButton'
import { Card } from '../components/common/Card'
import { EmptyState } from '../components/common/EmptyState'
import { PageWait } from '../components/common/PageWait'
import { primaryButton, secondaryButton } from '../components/common/buttons'
import type { Chip } from '../components/common/FilterChips'
import { ListDetail } from '../components/common/ListDetail'
import { isTyping } from '../components/common/isTyping'
import type { PillTone } from '../components/common/Pill'
import { NeedsList } from '../components/needs/NeedsList'
import { SpotCheckDetail } from '../components/spot/SpotCheckDetail'
import { useShellRefresh } from '../context'
import { ApiError, getSpotCheck, judgeLine, startSpotSample } from '../services/api'
import type { LineOut, SpotCounts, SpotItem, SpotSample, SpotVerdict } from '../types'
import { showError, showInfo, showSuccess } from '../components/common/toast'

type FilterKey = 'to_check' | 'good' | 'back'

const EMPTY_TEXT: Record<FilterKey, string> = {
  to_check: 'Nothing left to check.',
  good: 'No lines marked good.',
  back: 'No lines sent back.',
}

interface SpotState {
  pool: number
  sample: SpotSample | null
  selectedId: number | null
  filter: FilterKey
}

function nextSelection(
  prevFilter: FilterKey,
  prevItems: SpotItem[],
  newItems: SpotItem[],
  lineId: number,
): number | null {
  if (prevFilter === 'to_check') {
    const at = prevItems.findIndex((i) => i.line.id === lineId)
    if (at >= 0) {
      for (let i = at + 1; i < newItems.length; i++) {
        if (newItems[i].verdict === null) return newItems[i].line.id
      }
      for (let i = 0; i < at; i++) {
        if (newItems[i].verdict === null) return newItems[i].line.id
      }
    }
    return lineId
  }

  const prevFiltered = prevItems.filter((i) =>
    prevFilter === 'good' ? i.verdict === 'good' : i.verdict === 'back',
  )
  const at = prevFiltered.findIndex((i) => i.line.id === lineId)
  const newFiltered = newItems.filter((i) =>
    prevFilter === 'good' ? i.verdict === 'good' : i.verdict === 'back',
  )
  if (newFiltered.length === 0) {
    return null
  }
  const stillThere = newFiltered.find((i) => i.line.id === lineId)
  if (stillThere) {
    return lineId
  }
  const nextItem = newFiltered[Math.min(Math.max(0, at), newFiltered.length - 1)]
  return nextItem?.line.id ?? null
}

export function SpotCheckPage({ slug }: { slug: string }): JSX.Element {
  const refreshRail = useShellRefresh()
  const [state, setState] = useState<SpotState | null>(null)
  const [reading, setReading] = useState(false) // on a phone: the picked line shows, not the sample
  const [failed, setFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [reads, setReads] = useState(0)
  useAssistantFocus({ line_id: state?.selectedId ?? undefined })
  useAssistantChanges(() => setReads((n) => n + 1))

  useEffect(() => {
    let current = true
    getSpotCheck(slug).then(
      (data) => {
        if (!current) return
        const firstId =
          data.sample?.items.find((i) => i.verdict === null)?.line.id ??
          data.sample?.items[0]?.line.id ??
          null
        // A read again (an assistant change) keeps the line and filter the person had, while that line is still in the sample.
        setState((prev) => {
          const kept = prev && data.sample?.items.some((i) => i.line.id === prev.selectedId)
          return {
            pool: data.pool,
            sample: data.sample,
            selectedId: kept ? prev.selectedId : firstId,
            filter: kept ? prev.filter : 'to_check',
          }
        })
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
  }, [slug, reads])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const step = e.key === 'j' || e.key === 'J' ? 1 : e.key === 'k' || e.key === 'K' ? -1 : 0
      if (!step || e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return

      setState((prev) => {
        if (!prev?.sample) return prev
        const filtered = prev.sample.items.filter((i) => {
          if (prev.filter === 'to_check') return i.verdict === null
          if (prev.filter === 'good') return i.verdict === 'good'
          if (prev.filter === 'back') return i.verdict === 'back'
          return true
        })
        const at = filtered.findIndex((i) => i.line.id === prev.selectedId)
        if (at < 0) {
          return filtered.length > 0 ? { ...prev, selectedId: filtered[0].line.id } : prev
        }
        const next = filtered[at + step]
        return next ? { ...prev, selectedId: next.line.id } : prev
      })
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const handleStartSample = () => {
    if (busy) return
    setBusy(true)
    return startSpotSample(slug).then(
      (data) => {
        setBusy(false)
        const selectedId =
          data.sample?.items.find((i) => i.verdict === null)?.line.id ??
          data.sample?.items[0]?.line.id ??
          null
        setState({
          pool: data.pool,
          sample: data.sample,
          selectedId,
          filter: 'to_check',
        })
        showSuccess('Sample started.')
      },
      (err: unknown) => {
        setBusy(false)
        // the pool shown here goes stale as lines are judged, so the server's 409 is the only reliable "empty" signal
        if (err instanceof ApiError && err.status === 409) showInfo('Nothing left to sample: no accepted lines remain.')
        else showError('Could not start a sample.')
      },
    )
  }

  const handleFilterChange = (key: string) => {
    const nextFilter = key as FilterKey
    setState((prev) => {
      if (!prev?.sample) return prev
      const filtered = prev.sample.items.filter((i) => {
        if (nextFilter === 'to_check') return i.verdict === null
        if (nextFilter === 'good') return i.verdict === 'good'
        if (nextFilter === 'back') return i.verdict === 'back'
        return true
      })
      const isKept = filtered.some((i) => i.line.id === prev.selectedId)
      const selectedId = isKept ? prev.selectedId : (filtered[0]?.line.id ?? null)
      return {
        ...prev,
        filter: nextFilter,
        selectedId,
      }
    })
  }

  const handleVerdict = (verdict: SpotVerdict, reason: string | null) => {
    if (busy || state?.selectedId === null || !state?.sample) return
    const lineId = state.selectedId
    setBusy(true)
    return judgeLine(slug, lineId, verdict, reason).then(
      (res) => {
        setBusy(false)
        refreshRail()
        showSuccess(verdict === 'good' ? 'Marked as good.' : 'Sent back.')
        setState((prev) => {
          if (!prev?.sample) return prev
          const items = prev.sample.items.map((i) => (i.line.id === lineId ? res : i))
          const counts: SpotCounts = {
            good: items.filter((i) => i.verdict === 'good').length,
            back: items.filter((i) => i.verdict === 'back').length,
            to_check: items.filter((i) => i.verdict === null).length,
          }
          const nextId = nextSelection(prev.filter, prev.sample.items, items, lineId)
          return {
            ...prev,
            sample: { ...prev.sample, items, counts },
            selectedId: nextId,
          }
        })
      },
      (err: unknown) => {
        setBusy(false)
        const msg =
          err instanceof ApiError && typeof err.detail === 'string'
            ? err.detail
            : err instanceof Error
              ? err.message
              : 'Could not save the verdict.'
        showError(msg)
        getSpotCheck(slug).then(
          (data) => {
            setState((prev) => {
              if (!prev) return prev
              const kept = data.sample?.items.some((i) => i.line.id === prev.selectedId)
              const fallback =
                data.sample?.items.find((i) => i.verdict === null)?.line.id ??
                data.sample?.items[0]?.line.id ??
                null
              return {
                ...prev,
                pool: data.pool,
                sample: data.sample,
                selectedId: kept ? prev.selectedId : fallback,
              }
            })
          },
          () => {},
        )
      },
    )
  }

  if (!state) return <PageWait title="Spot-check" error={failed && 'Could not load the spot-check.'} />

  if (!state.sample) {
    return (
      <div className="flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:p-4">
        <h1 className="whitespace-nowrap text-page font-semibold">Spot-check</h1>
        <Card className="flex-1">
          {state.pool === 0 ? (
            <EmptyState title="Nothing to spot-check yet">
              <Link to={`/p/${slug}/pipeline`} className={secondaryButton}>Go to Pipeline</Link>
            </EmptyState>
          ) : (
            <EmptyState
              title="No sample yet"
              note={`${state.pool.toLocaleString('en-US')} ${state.pool === 1 ? 'line' : 'lines'} waiting to be sampled`}
            >
              <BusyButton className={primaryButton} onClick={() => handleStartSample()} disabled={busy}>
                Start a sample
              </BusyButton>
            </EmptyState>
          )}
        </Card>
      </div>
    )
  }

  const sample = state.sample
  const finished = sample.counts.to_check === 0
  const chips: Chip[] = [
    { key: 'to_check', label: 'To check', count: sample.counts.to_check },
    { key: 'good', label: 'Looks good', count: sample.counts.good },
    { key: 'back', label: 'Sent back', count: sample.counts.back },
  ]

  const filteredItems = sample.items.filter((item) => {
    if (state.filter === 'to_check') return item.verdict === null
    if (state.filter === 'good') return item.verdict === 'good'
    if (state.filter === 'back') return item.verdict === 'back'
    return true
  })

  const selectedItem = sample.items.find((i) => i.line.id === state.selectedId) ?? null

  const open = reading && selectedItem !== null

  const badge = (line: LineOut) => {
    const item = sample.items.find((i) => i.line.id === line.id)
    if (!item || !item.verdict) return null
    if (item.verdict === 'good') return { label: 'Looks good', tone: 'moss' as PillTone }
    if (item.verdict === 'back') return { label: 'Sent back', tone: 'crimson' as PillTone }
    return null
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-3.5 p-5 max-[720px]:p-4">
      <div className={`flex items-start justify-between gap-4 ${open ? 'max-[720px]:hidden' : ''}`}>
        <div>
          <h1 className="whitespace-nowrap text-page font-semibold">Spot-check</h1>
          <p className="text-body text-muted">Audit a random sample of auto-accepted lines. G looks good, S sends back, J / K next, previous.</p>
        </div>
        <BusyButton
          className={finished ? primaryButton : secondaryButton}
          onClick={() => handleStartSample()}
          disabled={busy}
        >
          Next sample
        </BusyButton>
      </div>

      {finished && (
        <div role="status" className="rounded-control border border-rule bg-surface px-4 py-2 text-body">
          All {sample.items.length} judged: {sample.counts.good} looks good, {sample.counts.back} sent back.
        </div>
      )}

      <ListDetail
        open={open}
        onBack={() => setReading(false)}
        list={<NeedsList
          items={filteredItems.map((item) => item.line)}
          total={filteredItems.length}
          selectedId={state.selectedId}
          onSelect={(id) => {
            setState((prev) => (prev ? { ...prev, selectedId: id } : prev))
            setReading(true)
          }}
          chips={chips}
          filter={state.filter}
          onFilter={handleFilterChange}
          filterLabel="Filter by verdict"
          emptyText={EMPTY_TEXT[state.filter]}
          badge={badge}
          footer={
            <div className="flex justify-between border-t border-rule px-4 py-2.5 text-meta text-muted">
              <span>{sample.counts.to_check} left</span>
              <span className="max-[720px]:hidden">J / K next, previous</span>
            </div>
          }
        />}
        detail={selectedItem ? (
          <SpotCheckDetail
            key={selectedItem.line.id}
            slug={slug}
            item={selectedItem}
            busy={busy}
            onVerdict={handleVerdict}
          />
        ) : (
          <Card className="flex items-center justify-center p-6 text-meta text-muted">No line selected.</Card>
        )}
      />
    </div>
  )
}
