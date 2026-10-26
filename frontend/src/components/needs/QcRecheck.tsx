import { useRef, useState, type JSX } from 'react'
import { ApiError, applyQcRecheck, previewQcRecheck } from '../../services/api'
import type { QcRecheckRecord, RecheckPreview, RecheckResult } from '../../types'
import { primaryButton, secondaryButton } from '../common/buttons'
import { relativeTime } from '../common/relativeTime'
import { ScrollRegion } from '../common/ScrollRegion'

const lines = (n: number) => `${n} ${n === 1 ? 'line' : 'lines'}`

const describeResult = (res: RecheckResult) =>
  res.sent_back === 0 ? `Re-checked ${lines(res.checked)}: none sent back` : `sent back ${res.sent_back}`

export interface QcRecheckProps {
  slug: string
  record: QcRecheckRecord | null
  /** The project could not be read, so the note and the run state are unknown; the server still refuses during a run. */
  noteFailed?: boolean
  runActive: boolean
  onApplied: () => void
}

/** The Re-check QC trigger, preview, and latest recheck note for Needs you. */
export function QcRecheck({
  slug,
  record,
  noteFailed = false,
  runActive,
  onApplied,
}: QcRecheckProps): JSX.Element {
  const [inFlight, setInFlight] = useState(false)
  const [preview, setPreview] = useState<RecheckPreview | null>(null)
  const [resultText, setResultText] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const inFlightRef = useRef(false)

  const note = record
    ? `QC sent ${lines(record.sent_back)} back, ${relativeTime(record.at)}, after ${record.cause}${
        Object.keys(record.by_reason).length > 0
          ? `: ${Object.entries(record.by_reason)
              .map(([label, count]) => `${label} ${count}`)
              .join(', ')}`
          : ''
      }`
    : null

  async function handleRecheckClick() {
    if (inFlightRef.current || runActive) return
    inFlightRef.current = true
    setInFlight(true)
    setError(null)
    setResultText(null)
    setPreview(null)
    try {
      const prev = await previewQcRecheck(slug)
      if (prev.would_send_back === 0) {
        const res = await applyQcRecheck(slug)
        setResultText(describeResult(res))
        onApplied()
      } else {
        setPreview(prev)
      }
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail || 'Could not complete QC re-check.')
    } finally {
      inFlightRef.current = false
      setInFlight(false)
    }
  }

  async function handleApply() {
    if (inFlightRef.current || runActive) return
    inFlightRef.current = true
    setInFlight(true)
    setError(null)
    try {
      const res = await applyQcRecheck(slug)
      setPreview(null)
      setResultText(describeResult(res))
      onApplied()
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail || 'Could not apply QC re-check.')
    } finally {
      inFlightRef.current = false
      setInFlight(false)
    }
  }

  function handleCancel() {
    setPreview(null)
    setError(null)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-4">
        {noteFailed ? (
          <p className="text-body text-muted">Could not read the QC note.</p>
        ) : note ? (
          <p className="text-body text-muted">{note}</p>
        ) : (
          <div />
        )}
        <div className="flex items-center gap-3">
          {resultText ? <span className="text-meta text-muted">{resultText}</span> : null}
          <button
            type="button"
            className={secondaryButton}
            disabled={runActive || inFlight}
            title={runActive ? 'A run is in progress' : undefined}
            onClick={() => void handleRecheckClick()}
          >
            Re-check QC
          </button>
        </div>
      </div>

      {error ? <p role="alert" className="text-meta text-crimson">{error}</p> : null}

      {preview && preview.would_send_back > 0 ? (
        <div className="rounded-card border border-rule bg-surface p-4 text-body text-ink">
          <div className="mb-2 font-semibold">
            Would send back {lines(preview.would_send_back)}
          </div>
          <div className="mb-3 flex flex-wrap gap-3">
            {Object.entries(preview.by_reason).map(([label, count]) => (
              <span key={label} className="text-meta text-muted">
                {label}: {count}
              </span>
            ))}
          </div>

          {preview.samples.length > 0 ? (
            <ScrollRegion label="Sample lines" className="mb-4 max-h-48 border-t border-rule pt-3">
              <ul className="space-y-2 text-meta">
                {preview.samples.map((s) => (
                  <li key={s.line_id} className="flex flex-col gap-0.5">
                    <div className="flex items-center gap-2">
                      <span className="text-muted">#{s.line_id}</span>
                      <span className="font-medium text-ink">{s.label}</span>
                      <span className="text-muted">— {s.message}</span>
                    </div>
                    <p className="truncate text-muted">{s.translation}</p>
                  </li>
                ))}
              </ul>
            </ScrollRegion>
          ) : null}

          <div className="flex items-center gap-2">
            <button
              type="button"
              className={primaryButton}
              disabled={inFlight || runActive}
              onClick={() => void handleApply()}
            >
              Send back {lines(preview.would_send_back)}
            </button>
            <button
              type="button"
              className={secondaryButton}
              disabled={inFlight}
              onClick={handleCancel}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}
