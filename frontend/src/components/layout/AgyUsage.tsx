import { ChartNoAxesColumn, RefreshCw, X } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { ApiError, getAgyUsage, getCodexUsage } from '../../services/api'
import { OPEN_LINK_MESSAGE } from '../../services/session'
import type { AgyUsageGroup, AgyUsageLimit, AgyUsageSnapshot } from '../../types'

function resetDuration(timestamp: string, now: number): string {
  const remaining = new Date(timestamp).getTime() - now
  if (remaining <= 0) return '-'
  const minutes = Math.ceil(remaining / 60_000)
  if (minutes < 60) return `${minutes}m`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h ${minutes % 60}m`
  return `${Math.floor(hours / 24)}d ${hours % 24}h`
}

function limitLabel(name: string): string {
  if (name === 'Weekly Limit Remaining' || name === 'Gemini 4 Argon Weekly Limit') return 'Weekly'
  if (name === 'Five Hour Limit Remaining') return 'Five-hour'
  return name
}

function remaining(limit: AgyUsageLimit): string {
  if (limit.disabled) return 'Off'
  return limit.remaining_percent === null ? '-' : `${limit.remaining_percent}%`
}

/** The snapshot to show after a read: a reply, or the previous one kept as stale when the read failed. */
function nextSnapshot(previous: AgyUsageSnapshot | null, outcome: PromiseSettledResult<AgyUsageSnapshot>, cli: string): AgyUsageSnapshot {
  if (outcome.status === 'fulfilled') {
    const result = outcome.value
    return result.error && !result.checked_at && previous?.checked_at ? { ...previous, stale: true, error: result.error } : result
  }
  const expired = outcome.reason instanceof ApiError && outcome.reason.status === 401
  return {
    groups: expired ? [] : previous?.groups ?? [],
    checked_at: expired ? null : previous?.checked_at ?? null,
    stale: !expired && !!previous?.checked_at,
    error: expired ? OPEN_LINK_MESSAGE : `Unable to read ${cli} usage.`,
  }
}

/** One CLI's limits; a group named as the part (Codex's single group) shows no name row of its own. */
function UsageTable({ title, groups, now }: { title: string; groups: AgyUsageGroup[]; now: number }) {
  return <table className="w-full table-fixed border-collapse text-left">
    <colgroup><col /><col className="w-[72px]" /><col className="w-[96px]" /></colgroup>
    <thead className="text-meta text-muted"><tr>
      <th scope="col" className="pt-2 font-normal">Limit</th>
      <th scope="col" className="pt-2 text-right font-normal">Remaining</th>
      <th scope="col" className="pt-2 text-right font-normal">Resets in</th>
    </tr></thead>
    {groups.map((group, index) => <tbody key={group.name} className={index ? 'border-t border-rule' : ''}>
      {group.name !== title && <tr><th scope="rowgroup" colSpan={3} className="break-words pt-2 pb-1 text-meta font-semibold [overflow-wrap:anywhere]">{group.name}</th></tr>}
      {group.limits.map(limit => <tr key={limit.name}>
        <td title={limit.description ?? undefined} className="break-words py-[3px] pr-2 [overflow-wrap:anywhere]">{limitLabel(limit.name)}</td>
        <td className={`py-[3px] text-right font-medium ${limit.remaining_percent === null ? 'text-muted' : limit.remaining_percent <= 10 ? 'text-ochre-ink' : ''}`}>{remaining(limit)}</td>
        <td className="py-[3px] text-right text-meta text-muted">{limit.resets_at ? <time dateTime={limit.resets_at} title={new Date(limit.resets_at).toLocaleString()}>{resetDuration(limit.resets_at, now)}</time> : '-'}</td>
      </tr>)}
      <tr aria-hidden="true"><td colSpan={3} className="h-2" /></tr>
    </tbody>)}
  </table>
}

export function AgyUsage() {
  const [open, setOpen] = useState(false)
  const [snapshot, setSnapshot] = useState<AgyUsageSnapshot | null>(null)
  const [codex, setCodex] = useState<AgyUsageSnapshot | null>(null)
  const [pending, setPending] = useState(false)
  const [now, setNow] = useState(Date.now)
  const control = useRef<HTMLButtonElement>(null)
  const root = useRef<HTMLDivElement>(null)
  const panel = useRef<HTMLElement>(null)
  const readId = useRef(0)
  const id = useId()

  async function read(refresh = false) {
    const current = ++readId.current
    setPending(true)
    // Each part shows as soon as its own read lands, and a failure in one never touches the other's rows.
    const part = (read: Promise<AgyUsageSnapshot>, set: typeof setSnapshot, cli: string) =>
      read.then(value => ({ status: 'fulfilled' as const, value }), reason => ({ status: 'rejected' as const, reason }))
        .then(outcome => {
          if (current !== readId.current) return
          set(previous => nextSnapshot(previous, outcome, cli))
          setNow(Date.now())
        })
    await Promise.all([part(getAgyUsage(refresh), setSnapshot, 'AGY'), part(getCodexUsage(refresh), setCodex, 'Codex')])
    if (current === readId.current) setPending(false)
  }

  function close(restoreFocus = true) {
    ++readId.current
    setOpen(false)
    setPending(false)
    if (restoreFocus) control.current?.focus()
  }

  useEffect(() => () => { ++readId.current }, [])

  useEffect(() => {
    if (!open) return
    function outside(event: MouseEvent) {
      if (!root.current?.contains(event.target as Node)) {
        close(!!panel.current?.contains(document.activeElement))
      }
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        event.preventDefault()
        close()
      }
    }
    document.addEventListener('click', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('click', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    const futureResets = [...(snapshot?.groups ?? []), ...(codex?.groups ?? [])].flatMap(group => group.limits.flatMap(limit => limit.resets_at ? [new Date(limit.resets_at).getTime() - Date.now()] : [])).filter(ms => ms > 0)
    const delay = Math.min(60_000, ...futureResets)
    const timer = setTimeout(() => setNow(Date.now()), delay)
    return () => clearTimeout(timer)
  }, [open, snapshot, codex, now])

  // A part whose CLI has no path on this machine is left out.
  const parts = [{ title: 'AGY', part: snapshot }, { title: 'Codex', part: codex }]
    .filter((p): p is { title: string; part: AgyUsageSnapshot } => !!p.part && !p.part.unset)
  const checkedAt = parts.find(p => p.part.checked_at)?.part.checked_at  // AGY's when it has one, else Codex's
  const low = parts.flatMap(p => p.part.groups).some(group => group.limits.some(limit => limit.remaining_percent !== null && limit.remaining_percent <= 10))
  return (
    <div ref={root}>
      <button ref={control} type="button" title="Usage" aria-label="Usage" aria-expanded={open} aria-controls={id}
        onClick={() => {
          if (open) close()
          else {
            setNow(Date.now())
            setOpen(true)
            void read()
          }
        }}
        className={`relative flex h-8 w-full items-center justify-center gap-2 rounded-control px-2.5 text-left text-body wide:justify-start max-[720px]:h-10 max-[720px]:justify-start max-[720px]:gap-3 max-[720px]:px-3 ${open ? 'bg-indigo-tint font-medium text-indigo' : 'text-muted hover:bg-paper max-[720px]:text-ink'}`}>
        <ChartNoAxesColumn size={16} aria-hidden="true" />
        <span className="sr-only wide:not-sr-only wide:flex-1 max-[720px]:not-sr-only max-[720px]:flex-1">Usage</span>
        {low && <span role="img" aria-label="Low quota" className="absolute right-1 top-0 size-1.5 rounded-full bg-ochre wide:static max-[720px]:static" />}
      </button>
      {open && <section ref={panel} id={id} role="dialog" aria-modal="false" aria-labelledby={`${id}-title`}
        className="fixed bottom-5 left-[68px] z-40 flex max-h-[calc(100dvh-40px)] w-[360px] max-w-[calc(100vw-80px)] flex-col rounded-card border border-rule bg-surface text-body text-ink wide:left-[220px] wide:max-w-[calc(100vw-232px)] max-[720px]:inset-x-2 max-[720px]:bottom-2 max-[720px]:max-h-[calc(100dvh-16px)] max-[720px]:w-auto max-[720px]:max-w-none">
        <header className="shrink-0 border-b border-rule px-3.5 pb-2.5 pt-3">
          <div className="flex items-center gap-2">
            <h2 id={`${id}-title`} className="flex-1 text-pane font-semibold">Usage</h2>
            <button type="button" aria-label="Close usage" onClick={() => close()} className="rounded-control p-1 text-muted hover:bg-paper"><X size={16} aria-hidden="true" /></button>
          </div>
          <p className="mt-px text-meta text-muted">Server account · all projects</p>
        </header>
        <div className="min-h-0 overflow-y-auto px-3.5 scroll-thin">
          {pending && !parts.length && <p role="status" className="py-3 text-muted">Checking usage…</p>}
          {!pending && !parts.length && snapshot?.unset && codex?.unset && <p className="py-3 text-muted">No CLI path set.</p>}
          {parts.map(({ title, part }, index) => <section key={title} aria-label={title}>
            <h3 className={`pt-2.5 text-meta font-semibold ${index ? 'border-t border-rule' : ''}`}>{title}</h3>
            {part.error && <p role="alert" className="py-2 text-ochre-ink">{part.stale ? 'Stale · ' : ''}{part.error}</p>}
            {!!part.groups.length && <UsageTable title={title} groups={part.groups} now={now} />}
          </section>)}
        </div>
        <footer className="flex shrink-0 items-center justify-between gap-2 border-t border-rule px-3.5 py-2">
          {checkedAt ? <time dateTime={checkedAt} title={new Date(checkedAt).toLocaleString()} className="text-meta text-muted">Checked {new Date(checkedAt).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time> : <span />}
          <button type="button" disabled={pending} onClick={() => void read(true)} className="flex items-center gap-1.5 rounded-control border border-rule px-2 py-1 text-meta hover:bg-paper disabled:opacity-50">
            <RefreshCw size={14} aria-hidden="true" className={pending ? 'animate-spin' : ''} />
            {pending ? 'Checking…' : 'Refresh'}
          </button>
        </footer>
      </section>}
    </div>
  )
}
