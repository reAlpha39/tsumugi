import { useRef, useState } from 'react'
import { ApiError, dismissQcIssue, fixPunctuation } from '../../services/api'
import type { LineOut } from '../../types'
import { secondaryButton } from '../common/buttons'

export interface QcIssueActionsProps {
  slug: string
  lineId: number
  rule: string
  issueKey?: string
  /** The issue's own text; it names the Dismiss button, since a line can show several. */
  message: string
  severity: 'error' | 'warning'
  /** Disables both buttons. */
  disabled?: boolean
  fixDisabled?: boolean
  /** Why Fix is disabled, shown as its tooltip. */
  fixTitle?: string
  dismissDisabled?: boolean
  /** True when a call starts and false when it settles, so a parent can hold its own actions meanwhile. */
  onBusy?: (busy: boolean) => void
  onChanged: (line: LineOut, action?: 'fix' | 'dismiss') => void
}

const buttonStyle = `${secondaryButton} text-meta`

/** Action buttons for QC warnings: Fix punctuation (for JP_PUNCTUATION) and Dismiss. */
export function QcIssueActions({
  slug,
  lineId,
  rule,
  issueKey,
  message,
  severity,
  disabled = false,
  fixDisabled = false,
  fixTitle,
  dismissDisabled = false,
  onBusy,
  onChanged,
}: QcIssueActionsProps) {
  const [inFlight, setInFlight] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inFlightRef = useRef(false)

  if (severity === 'error') return null

  const isPunctuation = rule === 'JP_PUNCTUATION'
  const fixBlocked = disabled || fixDisabled
  const dismissBlocked = disabled || dismissDisabled

  async function run(action: 'fix' | 'dismiss', blocked: boolean, call: () => Promise<LineOut>, failure: string) {
    if (inFlightRef.current || blocked) return
    inFlightRef.current = true
    setInFlight(true)
    onBusy?.(true)
    setError(null)
    try {
      onChanged(await call(), action)
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : undefined
      setError(detail || failure)
    } finally {
      inFlightRef.current = false
      setInFlight(false)
      onBusy?.(false)
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <div className="flex items-center gap-1.5">
        {isPunctuation && (
          <button
            type="button"
            className={buttonStyle}
            disabled={fixBlocked || inFlight}
            title={fixDisabled ? fixTitle : undefined}
            onClick={() =>
              void run('fix', fixBlocked, () => fixPunctuation(slug, lineId), 'Could not fix punctuation.')
            }
          >
            Fix punctuation
          </button>
        )}
        <button
          type="button"
          className={buttonStyle}
          aria-label={`Dismiss: ${message}`}
          disabled={dismissBlocked || inFlight}
          onClick={() =>
            void run(
              'dismiss',
              dismissBlocked,
              () => dismissQcIssue(slug, lineId, rule, issueKey),
              'Could not dismiss issue.',
            )
          }
        >
          Dismiss
        </button>
      </div>
      {error && (
        <p role="alert" className="text-meta text-crimson">
          {error}
        </p>
      )}
    </div>
  )
}
