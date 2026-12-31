import { useEffect, useState } from 'react'
import { Pill } from '../common/Pill'
import { formatElapsed } from './figures'
import type { RunLook } from './runLook'

export function StatePill({ look: { word, tone, Icon, hollow } }: { look: RunLook }) {
  return (
    <Pill tone={tone}>
      {Icon ? (
        <Icon size={14} aria-hidden="true" className="shrink-0" />
      ) : (
        <span aria-hidden="true" className={`inline-block size-2 shrink-0 rounded-full ${hollow ? 'border border-current' : 'bg-current'}`} />
      )}
      {word}
    </Pill>
  )
}

const formatClock = (iso: string) => new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })

/** The current time, ticking each second while `live`. */
function useNow(live: boolean): number {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!live) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [live])
  return now
}

/** How long a run has taken and when it began; it ticks until `ended` is set. */
export function LiveTime({ begun, ended, className }: { begun: string; ended?: string | null; className?: string }) {
  const now = useNow(!ended)
  const elapsed = (ended ? Date.parse(ended) : now) - Date.parse(begun)
  return (
    <span className={className}>
      {formatElapsed(elapsed)}, started {formatClock(begun)}
    </span>
  )
}
