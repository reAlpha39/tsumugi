import { useEffect, useId, useRef, useState, type JSX } from 'react'
import { getLineDetail } from '../../services/api'
import type { LineContext, SpotItem, SpotVerdict } from '../../types'
import { dangerButton, primaryButton } from '../common/buttons'
import { Card } from '../common/Card'
import { isTyping } from '../common/isTyping'
import { Pill, type PillTone } from '../common/Pill'
import { ScrollRegion } from '../common/ScrollRegion'
import { LineHistory } from '../lines/LineHistory'
import { MessageWindow } from '../lines/MessageWindow'
import { ContextGrid } from '../needs/ContextGrid'

const VERDICT_PILL: Record<SpotVerdict | 'to_check', { label: string; tone: PillTone }> = {
  to_check: { label: 'To check', tone: 'neutral' },
  good: { label: 'Looks good', tone: 'moss' },
  back: { label: 'Sent back', tone: 'crimson' },
}

export interface SpotCheckDetailProps {
  slug: string
  item: SpotItem
  busy: boolean
  error: string | null
  onVerdict: (verdict: SpotVerdict, reason: string | null) => void
}

/** One spot-check line: location, verdict status, surrounding context, message window, history, and verdict controls. */
export function SpotCheckDetail({
  slug,
  item,
  busy,
  error,
  onVerdict,
}: SpotCheckDetailProps): JSX.Element {
  const [prevLineId, setPrevLineId] = useState(item.line.id)
  const [reason, setReason] = useState(item.reason ?? '')
  const [context, setContext] = useState<{ id: number; before: LineContext[]; after: LineContext[] } | null>(null)
  const reasonId = useId()

  if (item.line.id !== prevLineId) {
    setPrevLineId(item.line.id)
    setReason(item.reason ?? '')
  }

  useEffect(() => {
    let current = true
    getLineDetail(slug, item.line.id).then(
      (data) => {
        if (!current) return
        setContext({ id: item.line.id, before: data.before, after: data.after })
      },
      () => {
        if (!current) return
        setContext({ id: item.line.id, before: [], after: [] })
      },
    )
    return () => {
      current = false
    }
  }, [slug, item.line.id])

  const latestRef = useRef({ item, reason, busy, onVerdict })
  useEffect(() => {
    latestRef.current = { item, reason, busy, onVerdict }
  })

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const latest = latestRef.current
      if (latest.busy) return
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (isTyping(e.target)) return

      const key = e.key.toLowerCase()
      if (key === 'g') {
        if (latest.item.verdict === 'good') return
        e.preventDefault()
        latest.onVerdict('good', null)
      } else if (key === 's') {
        if (latest.item.verdict === 'back') return
        e.preventDefault()
        const trimmed = latest.reason.trim()
        latest.onVerdict('back', trimmed.length > 0 ? trimmed : null)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const line = item.line
  const orphaned = line.status === 'orphaned'
  const title = orphaned ? line.file_path : `${line.file_path}, line ${line.ordinal}`
  const lineTypeCap = line.line_type.charAt(0).toUpperCase() + line.line_type.slice(1)
  const subtitle = line.speaker_raw ? `${lineTypeCap}, ${line.speaker_raw}` : lineTypeCap
  const pill = VERDICT_PILL[item.verdict ?? 'to_check']
  const before = context?.id === line.id ? context.before : []
  const after = context?.id === line.id ? context.after : []

  return (
    <Card as="section" aria-label="Line detail" className="flex min-h-0 flex-col overflow-hidden">
      <div className="flex items-start justify-between gap-4 border-b border-rule px-5 py-3.5">
        <div className="min-w-0">
          <h3 className="truncate text-pane font-semibold">{title}</h3>
          <p className="truncate text-meta text-muted">{subtitle}</p>
        </div>
        <Pill tone={pill.tone}>{pill.label}</Pill>
      </div>

      <ScrollRegion label="Detail body" className="@container flex flex-1 flex-col gap-6 px-5 py-4">
        <ContextGrid before={before} line={line} after={after} />

        {!orphaned && (
          <MessageWindow speaker={line.speaker_raw} preview={line.preview} size="wide" />
        )}

        <div>
          <h3 className="mb-2 text-pane font-semibold">History</h3>
          <LineHistory slug={slug} lineId={line.id} refresh={item.verdict} />
        </div>
      </ScrollRegion>

      <div className="flex flex-col gap-3 border-t border-rule bg-surface px-5 py-3">
        {error && (
          <p role="alert" className="text-body text-crimson">
            {error}
          </p>
        )}
        <div>
          <label htmlFor={reasonId} className="mb-1 block text-meta text-muted">
            Reason for sending back (optional)
          </label>
          <input
            id={reasonId}
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="w-full rounded-control border border-rule bg-input px-3 py-1.5 text-body"
          />
        </div>
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={primaryButton}
              disabled={item.verdict === 'good' || busy}
              onClick={() => onVerdict('good', null)}
            >
              Looks good
            </button>
            <button
              type="button"
              className={dangerButton}
              disabled={item.verdict === 'back' || busy}
              onClick={() => {
                const trimmed = reason.trim()
                onVerdict('back', trimmed.length > 0 ? trimmed : null)
              }}
            >
              Send back
            </button>
          </div>
          <span className="text-meta text-muted">G looks good, S sends back</span>
        </div>
      </div>
    </Card>
  )
}
